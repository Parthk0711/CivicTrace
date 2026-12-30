"""Render private A4 records on demand. Never store generated documents."""
from io import BytesIO
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import defer

from .auth import current_user
from .db import ROOT, database
from .letters import ist
from .models import Audit, Category, Department, Evidence, Feedback, Resolution, User
from .resources import heavy_work
from .workflow import CLOSED, complaint_code, lookup

router = APIRouter()


def document(ref):
    from fpdf import FPDF

    class Record(FPDF):
        def header(self):
            self.set_fill_color(11, 23, 38)
            self.rect(0, 0, 210, 30, "F")
            self.set_fill_color(15, 160, 144)
            self.rect(0, 30, 210, 1, "F")
            self.set_xy(17, 6)
            self.set_font("Helvetica", "B", 18)
            self.set_text_color(255, 255, 255)
            self.cell(90, 9, "CivicTrace")
            self.set_font("Helvetica", "B", 11)
            self.cell(86, 9, ref, align="R")
            self.set_xy(17, 16)
            self.set_text_color(133, 241, 222)
            self.set_font("Helvetica", "", 10)
            self.cell(0, 7, "Track Every Action. Trust Every Resolution.")
            self.set_y(39)

        def footer(self):
            self.set_y(-17)
            self.set_draw_color(205, 223, 227)
            self.line(17, self.y, 193, self.y)
            self.set_font("Helvetica", "", 9)
            self.set_text_color(71, 91, 109)
            self.cell(158, 10, "Team TechForge  |  Independent prototype. No government affiliation.")
            self.cell(18, 10, str(self.page_no()), align="R")

        def field(self, label, text, size=11):
            if self.will_page_break(20):
                self.add_page()
            self.set_text_color(8, 112, 103)
            self.set_font("Helvetica", "B", 9)
            self.cell(0, 6, label.upper(), new_x="LMARGIN", new_y="NEXT")
            self.set_text_color(23, 32, 51)
            self.set_font("Noto", "", size)
            self.multi_cell(0, 7 if size < 14 else 10, str(text), new_x="LMARGIN", new_y="NEXT")
            self.ln(3)

    pdf = Record(format="A4")
    pdf.set_margins(17, 39, 17)
    pdf.set_auto_page_break(True, 23)
    for family in ("Noto", "Devanagari"):
        pdf.add_font(family, fname=ROOT / "backend" / "fonts" / (family + ".ttf"))
    pdf.set_fallback_fonts(["Devanagari"])
    pdf.set_text_shaping(True)
    pdf.add_page()
    return pdf


def render(session, row, user, final):
    pdf = document(complaint_code(row))
    events = session.scalars(select(Audit).where(Audit.complaint_id == row.id, Audit.action != "note")
                             .order_by(Audit.timestamp, Audit.id)).all()
    initial = next((a.details for a in events if a.action == "assigned"), {})
    category = next((e.details.get("previous_category_id") for e in events if e.action == "recategorize"), None)
    dep = row.department_id if final else initial.get("department_id") or row.department_id
    pdf.field("Private record" + (" / demo" if row.synthetic else ""),
              "Final resolution report" if final else "Complaint acknowledgement", 20)
    pdf.field("Complaint", row.title, 14)
    pdf.field("Citizen", session.get(User, row.citizen_id).name)
    pdf.field("Registered", ist(row.created_at))
    pdf.field("Status at closure" if final else "Status at registration",
              row.state if final else next((e.state for e in events if e.action == "assigned"), "Submitted"))
    pdf.field("Category", session.get(Category, category or row.category_id).name)
    pdf.field("Responsible department", session.get(Department, dep).name)
    pdf.field("Location", f"{row.address} · {row.ward}")
    pdf.field("Expected resolution at registration", ist(row.original_deadline))
    pdf.field("Description", row.description)
    if not final:
        return bytes(pdf.output())
    pdf.field("Closed", ist(row.closed_at))
    pdf.field("Citizen verification", "Verified by citizen" if row.state == "Citizen Verified"
              else "Supervisor-authorised closure without citizen verification")
    pdf.field("Responsible officer", session.get(User, row.officer_id).name if row.officer_id else "Unassigned")
    missed = row.escalated_at or (row.closed_at and row.closed_at > row.deadline)
    pdf.field("TraceClock", ("Deadline missed" if missed else "Within deadline") + " · Due " + ist(row.deadline))
    for event in events:
        pdf.field(ist(event.timestamp) + " / " + event.actor_role,
                  event.action.replace("_", " ").capitalize() + " · " + event.state +
                  (("\n" + event.reason) if event.reason else ""))
    attempts = session.scalars(select(Resolution).where(Resolution.complaint_id == row.id)
                               .order_by(Resolution.id)).all()
    for attempt in attempts:
        pdf.field(f"Attempt {attempt.id} / {ist(attempt.submitted_at)}",
                  f"{session.get(User, attempt.officer_id).name} · {attempt.action}\n{attempt.remarks}\n"
                  f"Decision: {attempt.decision or 'No citizen decision'}")
    rating = session.scalar(select(Feedback).where(Feedback.complaint_id == row.id))
    if rating:
        comment = rating.comment if user.id == rating.citizen_id else "Written feedback private to citizen"
        pdf.field("Citizen feedback", f"{rating.rating}/5 · {comment or 'No written review'}")
    else:
        pdf.field("Citizen feedback", "No review recorded")
    records = session.scalars(select(Evidence).options(defer(Evidence.content)).where(
        Evidence.complaint_id == row.id, Evidence.kind.in_(("before", "after"))).order_by(Evidence.id))
    for item in records:
        if pdf.will_page_break(90):
            pdf.add_page()
        suffix = f" / attempt {item.resolution_id}" if item.resolution_id else ""
        pdf.field("Evidence / " + item.kind + suffix, ist(item.uploaded_at) +
                  (" · ProofGate flagged for review" if item.checks.get("warnings") else ""))
        try:
            src = BytesIO(item.content) if item.content else ROOT / "evidence" / item.storage_key
            with Image.open(src) as image:
                image.thumbnail((900, 600))
                thumb = BytesIO()
                image.convert("RGB").save(thumb, "JPEG", quality=80)
                pdf.image(thumb, x=17, y=pdf.y, w=113, h=66, keep_aspect_ratio=True)
            pdf.ln(71)
        except OSError:
            pdf.field("Evidence", "Image unavailable")
        session.expire(item, ["content"])
    return bytes(pdf.output())


@router.get("/api/complaints/{complaint_id}/reports/{kind}")
def report(complaint_id: int, kind: Literal["acknowledgement", "resolution"],
           session=Depends(database), user=Depends(current_user)):
    row = lookup(session, user, complaint_id)
    final = kind == "resolution"
    if final and row.state not in CLOSED:
        raise HTTPException(409, "A resolution report is available after closure.")
    with heavy_work:
        data = render(session, row, user, final)
    return Response(data, media_type="application/pdf", headers={
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Disposition": f'attachment; filename="{complaint_code(row)}-{kind}.pdf"'})
