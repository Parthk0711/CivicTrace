"""One-time account operations. Pending registrations have no user or JWT."""
import hmac
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import select, update

from .auth import activate, current_user, email_address, grant, limited, passwords
from .db import database, SQLITE
from .mail import (PREFERENCES, account_notice, flag, enqueue, eligible,
                   challenge_value, digest, configured)
from .models import Challenge, RateLimit, User, now
from .resources import heavy_work

router = APIRouter(prefix="/api")
INVALID = "This link has expired or is invalid. Request another link."
CODE_ERROR = "Invalid or expired code. Check the code or request a new one."


class Address(BaseModel):
    email: str = Field(max_length=254)


class Reset(BaseModel):
    token: str = Field(max_length=128)
    password: str = Field(min_length=8, max_length=128)
    confirmation: str = Field(min_length=8, max_length=128)


class Ticket(BaseModel):
    ticket: str = Field(max_length=64)


class Verification(Ticket):
    code: str = Field(pattern=r"^[0-9]{6}$")


def issue(session, kind, email, name, password_hash=None):
    stamp = now()
    if kind == "otp":
        # Atomic per-address cooldown also covers concurrent re-registration and resend.
        if SQLITE:
            from sqlalchemy.dialects.sqlite import insert
        else:
            from sqlalchemy.dialects.postgresql import insert
        from .mail import keyed
        claim = insert(RateLimit).values(key=keyed("otp-cooldown:"+email), count=1, expires=stamp+60)
        reserved = session.scalar(claim.on_conflict_do_update(index_elements=["key"],
            set_={"expires": stamp+60}, where=RateLimit.expires <= stamp).returning(RateLimit.count))
        if not reserved:
            raise HTTPException(429, "Wait 60 seconds before requesting another code.")
    ticket = secrets.token_hex(32)
    session.execute(update(Challenge).where(Challenge.email == email, Challenge.kind == kind,
                                          ~Challenge.used).values(used=True, password_hash=None))
    row = Challenge(id=ticket, kind=kind, email=email, name=name, issued=stamp,
                    expires=stamp + (600 if kind == "otp" else 900), password_hash=password_hash)
    row.digest = digest(kind, ticket, challenge_value(kind, ticket))
    session.add(row)
    session.flush()
    enqueue(session, kind, ticket, None, {"challenge": ticket})
    session.commit()
    return {"verification_required": True, "ticket": ticket, "retry_after": 60}


def registration(session, name, email, password_hash):
    if not flag("EMAIL_VERIFICATION_ENABLED"):
        return activate(session, User(name=name, email=email, password=password_hash))
    if not configured() or not eligible(email):
        raise HTTPException(503, "Email verification is unavailable for this address.")
    if session.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "This email is already registered.")
    if session.scalar(select(Challenge.id).where(Challenge.email == email, Challenge.kind == "otp",
                                                  Challenge.issued > now() - 60)):
        raise HTTPException(429, "Wait 60 seconds before requesting another code.")
    return issue(session, "otp", email, name, password_hash)


@router.post("/forgot-password")
def forgot(data: Address, request: Request, session=Depends(database)):
    address = email_address(data.email)
    limited(session, request, "recovery", 12, 900)
    limited(session, request, "recovery:" + address, 3, 900, shared=True)
    if not configured():
        raise HTTPException(503, "Password recovery is unavailable while email is disabled.")
    user = session.scalar(select(User).where(User.email == address).with_for_update())
    if user and eligible(address):
        issue(session, "reset", address, user.name)
    return {"message": "If the account is eligible, check your inbox for a link valid for 15 minutes."}


@router.post("/reset-password")
def reset(data: Reset, request: Request, session=Depends(database)):
    limited(session, request, "reset", 15, 900)
    if data.password != data.confirmation:
        raise HTTPException(422, "Passwords do not match.")
    token_hash = digest("reset", "", data.token)
    email = session.scalar(select(Challenge.email).where(Challenge.kind == "reset",
                           Challenge.digest == token_hash, ~Challenge.used, Challenge.expires > now()))
    if not email or not eligible(email):
        raise HTTPException(400, INVALID)
    with heavy_work:
        password = passwords.hash(data.password)
    user = session.scalar(select(User).where(User.email == email).with_for_update())
    claimed = session.execute(update(Challenge).where(Challenge.digest == token_hash, ~Challenge.used,
                              Challenge.expires > now()).values(used=True))
    if not user or claimed.rowcount != 1:
        raise HTTPException(400, INVALID)
    session.execute(update(Challenge).where(Challenge.email == email).values(used=True, password_hash=None))
    user.password = password
    user.session_version += 1
    account_notice(session, user, "changed", "Password changed", str(user.session_version))
    session.commit()
    return {"changed": True}


@router.post("/resend-code")
def resend(data: Ticket, request: Request, session=Depends(database)):
    limited(session, request, "resend", 8, 3600)
    row = session.scalar(select(Challenge).where(Challenge.id == data.ticket, Challenge.kind == "otp",
                         ~Challenge.used, Challenge.issued > now() - 86400).with_for_update())
    if not row or not configured():
        raise HTTPException(400, CODE_ERROR)
    if row.issued > now() - 60:
        raise HTTPException(429, "Wait 60 seconds before requesting another code.")
    if not session.execute(update(Challenge).where(Challenge.id == row.id, ~Challenge.used)
                           .values(used=True)).rowcount:
        raise HTTPException(400, CODE_ERROR)
    password_hash, row.password_hash = row.password_hash, None
    return issue(session, "otp", row.email, row.name, password_hash)


@router.post("/verify-email")
def verify(data: Verification, request: Request, session=Depends(database)):
    limited(session, request, "verify", 30, 900)
    row = session.scalar(update(Challenge).where(Challenge.id == data.ticket, Challenge.kind == "otp",
                         ~Challenge.used, Challenge.expires > now(), Challenge.attempts < 5)
                         .values(attempts=Challenge.attempts + 1).returning(Challenge))
    if not row or not hmac.compare_digest(row.digest, digest("otp", data.ticket, data.code)):
        session.commit()
        raise HTTPException(400, CODE_ERROR)
    user = User(name=row.name, email=row.email, password=row.password_hash, verified_at=now())
    row.password_hash, row.used = None, True
    activate(session, user)
    return grant(user)


@router.get("/email-preferences")
def settings(user=Depends(current_user)):
    return {"enabled": configured() and eligible(user.email),
            "preferences": {k: (user.email_preferences or {}).get(k, True)
                            for k in PREFERENCES if k != "summaries" or user.role == "admin"}}


@router.put("/email-preferences")
def save(values: dict[str, StrictBool], session=Depends(database), user=Depends(current_user)):
    if not values.keys() <= settings(user)["preferences"].keys():
        raise HTTPException(422, "Unknown email preference.")
    user.email_preferences = {**(user.email_preferences or {}), **values}
    session.commit()
    return settings(user)
