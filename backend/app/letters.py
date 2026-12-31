from datetime import datetime, timedelta, timezone
from html import escape

from sqlalchemy import func, select

from .models import Audit, Category, Complaint, Department, Notification, User

IST = timezone(timedelta(hours=5, minutes=30))
TITLES = {
    "resolution_review":"Supervisor review requested", "edit":"Complaint updated", "withdraw":"Complaint withdrawn",
    "assigned": "Complaint registered and routed", "reassign": "Officer assignment changed",
    "officer_role_changed": "Reassignment required", "start": "Officer accepted the case and started work",
    "transfer": "Department changed", "resolution": "Resolution proposed for citizen verification",
    "accept": "Citizen verified the resolution", "reject": "Citizen disputed the resolution",
    "close": "Supervisor recorded a closure", "reopen": "Supervisor reopened the complaint",
    "progress": "Officer progress update", "feedback_submitted": "Feedback received",
    "feedback_edited": "Feedback updated", "escalated": "Deadline missed and complaint escalated",
    "reminder": "Resolution deadline approaching", "verification": "Resolution review due",
    "deadline": "Deadline updated", "clarification": "Clarification requested",
    "recategorize": "Complaint category updated", "supplement": "Additional evidence submitted",
}


def ist(value):
    return datetime.fromtimestamp(value, IST).strftime("%d %b %Y, %H:%M IST") if value else "Not recorded"


def letter(session, mail, recipient, base, value=None):
    from .workflow import complaint_code
    kind = mail.kind
    cards = []
    links = [("Explore Your Dashboard", "/workspace")]
    if kind == "reset":
        title = "Reset your CivicTrace password"
        body = "Use this private link within 15 minutes. If you did not request this change, ignore this email."
        links = [("Reset My Password", "/reset-password#token=" + value)]
        cards = [("Link expires", ist(recipient.expires))]
    elif kind == "otp":
        title = "Verify your CivicTrace email"
        body = "Enter this code in your registration tab within 10 minutes. Never share it with anyone."
        cards = [("Verification code", value), ("Expires", ist(recipient.expires))]
        links = [("Return to verification", "/verify-email")]
    elif kind == "changed":
        title = "Your CivicTrace password changed"
        body = "We signed out your previous sessions. If this was unexpected, recover your account immediately."
        cards = [("Changed", ist(mail.created))]
        links = [("Sign in", "/login"), ("Recover account", "/forgot-password")]
    elif kind == "welcome":
        title = "Welcome to CivicTrace — Your Voice Matters!"
        body = "Report a civic issue, attach photographs and follow the responsible department's progress."
        cards = [("Stay informed", "Receive status updates and track deadlines."),
                 ("Review the work", "Accept or reject a proposed resolution, then rate the service and leave feedback.")]
        links.insert(0, ("Report Your First Issue", "/workspace/report"))
    elif kind == "summary":
        title = "Daily complaint registration summary"
        start = mail.context["day"] * 86400
        count = session.scalar(select(func.count(Notification.id)).where(
            Notification.user_id == recipient.id, Notification.category == "assignments",
            Notification.message.like("%submitted and assigned%"), Notification.created_at >= start,
            Notification.created_at < start + 86400))
        body = "Review incoming cases and outstanding assignments in the workspace."
        cards = [("New complaints", str(count)), ("Period ending", ist(start + 86400))]
    else:
        ctx = mail.context
        row = session.get(Complaint, ctx["complaint"])
        event = session.get(Audit, ctx["audit"]) if ctx.get("audit") else None
        ref = complaint_code(row)
        title = ref + " · " + TITLES.get(kind, "Complaint update")
        body, label = {
            "citizen": ("Review the timeline for your next step.", "View Complaint"),
            "officer": ("Check the deadline and record the next action.", "Open Assigned Complaint"),
            "supervisor": ("Review the evidence, assignment and any outstanding decisions.", "Review Complaint"),
            "admin": ("Review the case and coordinate any required intervention.", "Review Complaint"),
        }[recipient.role]
        if recipient.role == "citizen" and kind in ("resolution", "verification"):
            body = "Compare the evidence, then accept or dispute the proposed resolution."
        if ctx["flagged"] and recipient.role in ("supervisor", "admin"):
            body = "ProofGate flagged evidence for human review. " + body
        if not row.officer_id:
            body = "An officer has not yet been assigned. " + body
        cards = [("Reference", ref), ("Complaint", row.title), ("Status", row.state),
                 ("Department", session.get(Department, row.department_id).name),
                 ("Officer", session.get(User, row.officer_id).name if row.officer_id else "Unassigned"),
                 ("Registered", ist(row.created_at)), ("Resolution deadline", ist(row.deadline)),
                 ("Update", ist(event.timestamp if event else mail.created))]
        if recipient.role == "officer":
            cards.extend([("Category", session.get(Category, row.category_id).name),
                          ("Locality", row.ward), ("Priority", row.priority)])
        if event and event.action in ("progress", "resolution", "clarification", "reopen", "close") and event.reason:
            cards.append(("Remarks", event.reason[:400]))
        links = [(label, f"/workspace/complaints/{row.id}")]
    greeting = "Hello " + recipient.name + ","
    footer = "Track Every Action. Trust Every Resolution."
    credit = "CivicTrace · Team TechForge · Independent prototype. No government affiliation."
    plain = "\n\n".join([greeting, title, body, *[f"{k}: {v}" for k, v in cards],
                         *[f"{label}: {base}{path}" for label, path in links], footer, credit])
    def safe(s):
        return escape(str(s)).replace("{", "&#123;").replace("}", "&#125;")
    fields = "".join(f'<div style="padding:10px;border-bottom:1px solid #dce5eb"><small>{safe(k)}</small>'
                     f'<br><strong>{safe(v)}</strong></div>' for k, v in cards)
    buttons = "".join(f'<a style="display:inline-block;background:#08766e;color:#fff;border-radius:8px;'
                      f'padding:13px;margin:8px 6px 0 0;text-decoration:none" href="{safe(base+path)}">'
                      f'{safe(label)}</a>' for label, path in links)
    html = f'''<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="background:#eef4f8;margin:0;font:16px/1.5 Arial,sans-serif;color:#172033">
<div style="max-width:580px;margin:auto;background:white;overflow-wrap:anywhere">
<div style="background:#0b1726;color:white;font-size:24px;padding:20px"><b>Civic<span style="color:#68dfcd">Trace</span></b></div>
<div style="padding:22px">{safe(greeting)}<h2>{safe(title)}</h2><p>{safe(body)}</p>
<div style="background:#f4f9fa;border-left:4px solid #08766e">{fields}</div><p>{buttons}</p>
<strong>{footer}</strong><br><small style="color:#526478">{credit}</small></div></div></body></html>'''
    plain = plain.replace("{{", "{ {").replace("{%", "{ %")
    return {"messageVersions": [{"to": [{"email": recipient.email}]}],
            "subject": title, "htmlContent": html, "textContent": plain}
