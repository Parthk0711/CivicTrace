"""Durable single-worker outbox. No provider calls from request transactions."""
import asyncio
import hashlib
import hmac
import logging
import os
import re
import uuid
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select, update, func, event

from .db import SECRET, PRODUCTION, SQLITE, Session
from .models import Challenge, Complaint, Notification, Outbox, RateLimit, User, now
from .letters import letter

if SQLITE:
    from sqlalchemy.dialects.sqlite import insert
else:
    from sqlalchemy.dialects.postgresql import insert

PREFERENCES = ("registration", "updates", "progress", "assignments", "deadlines",
               "resolutions", "feedback", "summaries")
SECURITY = ("otp", "reset", "changed")
LOG = logging.getLogger(__name__)


def flag(name):
    return os.getenv(name, "").lower() in ("1", "true", "on")


def eligible(address):
    return bool(re.fullmatch(r"[^<>\s@,;]+@[\w.-]+\.[a-zA-Z]{2,}", address)
                and not address.lower().endswith(".test"))


def base_url():
    value = os.getenv("APP_BASE_URL", "https://civictrace-ub1b.onrender.com").rstrip("/")
    url = urlsplit(value)
    local = not PRODUCTION and url.hostname in ("localhost", "127.0.0.1") and url.scheme == "http"
    if (url.scheme != "https" and not local) or not url.hostname or url.username or url.path or url.query or url.fragment:
        raise ValueError("Invalid application origin")
    return value


def configured():
    try:
        return bool(flag("EMAIL_ENABLED") and os.getenv("BREVO_API_KEY")
                    and eligible(os.getenv("BREVO_SENDER_EMAIL", "")) and base_url()
                    and len(SECRET) >= 32 and SECRET != "local-dev-only-change-this-secret")
    except ValueError:
        return False


def keyed(value):
    return hmac.new(SECRET.encode(), value.encode(), hashlib.sha256).hexdigest()


def challenge_value(kind, ticket):
    # A random 256-bit nonce + server PRF allows retries without storing bearer values.
    raw = keyed(f"outbound/v1/{kind}/{ticket}")
    return str(int(raw, 16) % 1000000).zfill(6) if kind == "otp" else raw


def digest(kind, ticket, value):
    return keyed(f"verify/v1/{ticket}/{value}") if kind == "otp" else hashlib.sha256(value.encode()).hexdigest()


def enqueue(session, kind, key, user, context, due=None):
    if (not configured() or session.info.get("suppress_mail")
            or (user and not eligible(user.email))):
        return
    session.info["mail_pending"] = True
    preference = context.get("preference")
    if user and preference and not (user.email_preferences or {}).get(preference, True):
        return
    uid = user.id if user else None
    session.execute(insert(Outbox).values(
        id=str(uuid.uuid4()), event_key=f"{uid}:{kind}:{key}", user_id=uid,
        kind=kind, context=context, state="queued", due=due or now(),
        priority=0 if kind in SECURITY else 1 if kind == "welcome" else 2,
    ).on_conflict_do_nothing(index_elements=["event_key"]))


@event.listens_for(Session, "after_commit")
def wake_after_commit(session):
    if not session.in_nested_transaction() and session.info.pop("mail_pending", False) and wake:
        loop, signal = wake
        if not loop.is_closed():
            loop.call_soon_threadsafe(signal.set)


def account_notice(session, user, kind, message, suffix):
    session.add(Notification(user_id=user.id, event_key=f"{kind}-{suffix}", message=message,
                             category="account", tone="success"))
    enqueue(session, kind, suffix, user, {})


def workflow_mail(session, row, recipients, key, action, event_id=None, suspicious=False):
    if not configured() or session.info.get("suppress_mail"):
        return
    preference = {
        "assigned": "registration", "transfer": "assignments", "reassign": "assignments",
        "officer_role_changed": "assignments", "progress": "progress", "deadline": "deadlines",
        "escalated": "deadlines", "reminder": "deadlines", "verification": "resolutions",
        "resolution": "resolutions", "reject": "resolutions", "accept": "resolutions",
        "reopen": "resolutions", "close": "resolutions", "feedback_submitted": "feedback",
        "feedback_edited": "feedback",
    }.get(action, "updates")
    # A savepoint confines optional outbox failures to this event.
    try:
        with session.begin_nested():
            for user in session.scalars(select(User).where(User.id.in_(recipients))):
                pref = preference
                if user.role == "admin" and action == "assigned" and row.officer_id:
                    if os.getenv("ADMIN_EMAIL_MODE", "summary") == "summary":
                        day = now() // 86400
                        enqueue(session, "summary", str(day), user, {"preference": "summaries", "day": day},
                                (day + 1) * 86400)
                        continue
                    pref = "summaries"
                elif action == "assigned" and user.role != "citizen":
                    pref = "assignments"
                enqueue(session, action, key, user, {"preference": pref, "role": user.role,
                    "complaint": row.id, "audit": event_id, "flagged": suspicious,
                    "deadline": row.deadline, "officer": row.officer_id})
    except Exception:
        LOG.warning("Optional email enqueue failed")


def prepare(session, mail):
    ctx = mail.context
    if mail.kind in ("reset", "otp"):
        row = session.get(Challenge, ctx["challenge"])
        if not row or row.used or row.expires <= now() or row.attempts >= 5:
            return
        value = challenge_value(row.kind, row.id)
        if digest(row.kind, row.id, value) != row.digest or not eligible(row.email):
            return
        return letter(session, mail, row, base_url(), value)
    user = session.get(User, mail.user_id)
    if (not user or not eligible(user.email)
            or not (user.email_preferences or {}).get(ctx.get("preference"), True)):
        return
    if mail.kind == "summary" and user.role != "admin":
        return
    if "complaint" in ctx:
        row = session.get(Complaint, ctx["complaint"])
        if not row or user.role != ctx["role"]:
            return
        if user.role == "officer" and (row.officer_id != user.id or row.department_id != user.department_id):
            return
        if user.role == "citizen" and row.citizen_id != user.id:
            return
        if mail.kind in ("verification", "reminder") and (row.closed_at or row.deadline != ctx["deadline"]
                or (mail.kind == "verification" and row.state != "Awaiting Citizen Verification")
                or (mail.kind == "reminder" and row.deadline <= now())):
            return
    return letter(session, mail, user, base_url())


def reserve(session, priority):
    day = now() // 86400
    limit = min(max(int(os.getenv("EMAIL_DAILY_LIMIT", "300")), 0), 300)
    if priority:
        limit -= min(20, limit // 10)
    if limit <= 0:
        return False
    stmt = insert(RateLimit).values(key=f"mail:{day}", count=1, expires=(day + 1) * 86400)
    # PostgreSQL's INSERT result can report an unknown rowcount even after a
    # successful upsert. The conditional update returns nothing only at quota.
    claimed = stmt.on_conflict_do_update(index_elements=["key"],
        set_={"count": RateLimit.count + 1}, where=RateLimit.count < limit)
    return session.scalar(claimed.returning(RateLimit.count)) is not None


def dispatch_one():
    if not configured():
        return False
    with Session() as session:
        stamp = now()
        available = (Outbox.state.in_(("queued", "retrying", "sending")), Outbox.due <= stamp)
        candidate = select(Outbox.id).where(*available).order_by(
            Outbox.priority, Outbox.due, Outbox.created, Outbox.id).limit(1).scalar_subquery()
        mail = session.scalar(update(Outbox).where(Outbox.id == candidate, *available)
                              .values(state="sending", due=stamp + 90).returning(Outbox))
        if not mail:
            return False
        try:
            payload = prepare(session, mail)
        except (ValueError, TypeError, KeyError, AttributeError):
            mail.state, mail.result = "failed", "template unavailable"
            session.commit()
            return True
        if not payload:
            mail.state, mail.result = "cancelled", "expired or no longer eligible"
        elif not reserve(session, mail.priority):
            mail.state, mail.result, mail.due = "retrying", "daily limit", (stamp // 86400 + 1) * 86400
        else:
            mail.attempts += 1
        session.commit()
        if mail.state != "sending":
            return True
        # Release the database connection before network I/O. A lease covers process restarts.
        payload["headers"] = {"idempotencyKey": mail.id}
        payload["sender"] = {"email": os.environ["BREVO_SENDER_EMAIL"],
                             "name": os.getenv("BREVO_SENDER_NAME") or "CivicTrace | Team TechForge"}
        if eligible(os.getenv("EMAIL_REPLY_TO", "")):
            payload["replyTo"] = {"email": os.environ["EMAIL_REPLY_TO"]}
        try:
            res = httpx.post("https://api.brevo.com/v3/smtp/email", json=payload,
                             headers={"api-key": os.environ["BREVO_API_KEY"]}, timeout=8)
            status = res.status_code
            info = res.json() if res.content else {}
        except (httpx.HTTPError, ValueError):
            status, info = 0, {}
        mail.result = f"HTTP {status}" if status else "provider unavailable"
        if 200 <= status < 300 and (info.get("messageId") or info.get("messageIds")):
            mail.state = "accepted"
        elif status == 400 and info.get("code") == "duplicate_parameter":
            mail.state, mail.result = "failed", "duplicate suppressed, acceptance unknown"
        elif (status in (0, 408, 429, 402) or status >= 500) and mail.attempts < 6:
            mail.state = "retrying"
            mail.due = now() + 10 * 2 ** (mail.attempts - 1)
            if status == 402 or (status == 429 and "credit" in str(info).lower()):
                mail.due = (stamp // 86400 + 1) * 86400
            elif status == 429 and res.headers.get("retry-after", "").isdigit():
                mail.due = max(mail.due, now() + int(res.headers["retry-after"]))
        else:
            mail.state = "failed"
        session.commit()
        return True


wake = None


def next_delay():
    with Session() as session:
        due = session.scalar(select(func.min(Outbox.due)).where(
            Outbox.state.in_(("queued", "retrying", "sending"))))
        return max(1, due - now()) if due else None


async def worker():
    global wake
    signal = asyncio.Event()
    wake = asyncio.get_running_loop(), signal
    try:
        while True:
            signal.clear()
            try:
                if await asyncio.to_thread(dispatch_one):
                    await asyncio.sleep(0.4)
                    continue
                delay = await asyncio.to_thread(next_delay)
            except Exception:
                LOG.warning("Mail worker temporarily unavailable")
                delay = 30
            try:
                await asyncio.wait_for(signal.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass
    finally:
        wake = None
