import argparse
import io
import os
from types import SimpleNamespace

from PIL import Image, ImageDraw
from sqlalchemy import delete, select

from .auth import hosted_demo_passwords, passwords
from .catalog import CATALOG, initialize_catalog
from .db import DEMO, PRODUCTION, Session
from .models import Audit, Category, Complaint, Department, Evidence, Notification, Resolution, Support, User, now
from .schemas import Action
from .workflow import evaluate_deadlines, evidence, submit, transition

def illustrative_image(repaired=False):
    image = Image.new("RGB", (480, 320), "#94abb7")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 84, 480, 320), fill="#657459")
    draw.polygon(((145, 85), (309, 85), (480, 320), (0, 320)), fill="#4d545b")
    draw.line((238, 91, 238, 290), fill="#ebcc80", width=5)
    if repaired:
        draw.rectangle((110, 135, 361, 270), fill="#30383f")
        draw.line((238, 135, 238, 270), fill="#ffe3a7", width=7)
    else:
        draw.polygon(((182, 184), (257, 167), (291, 190), (273, 236), (208, 242), (163, 213)), fill="#20252b")
        draw.ellipse((195, 200, 255, 219), fill="#7897aa")
    draw.rectangle((0, 296, 480, 320), fill="#101d29")
    draw.text((12, 302), "CIVICTRACE / SYNTHETIC DEMONSTRATION ILLUSTRATION", fill="white")
    stream = io.BytesIO()
    image.save(stream, "PNG")
    return stream.getvalue()

def demo_user(session, short, name, role, department_id=None):
    address = f"{short}@civictrace.test"
    user = session.scalar(select(User).where(User.email == address))
    if user is None:
        password = hosted_demo_passwords()[role] if PRODUCTION else os.getenv("DEMO_PASSWORD", "CivicTrace2027!")
        if not password or len(password) < 12:
            raise RuntimeError("Demo passwords must contain at least 12 characters.")
        user = User(email=address, name=name, role=role, department_id=department_id,
                    password=passwords.hash(password))
        session.add(user)
        session.flush()
    if user.role != role or user.department_id != department_id:
        raise RuntimeError(f"Unexpected role or department for reserved demo account {short}.")
    return user

def populate(session):
    if PRODUCTION and DEMO:
        hosted_demo_passwords()
    initialize_catalog(session)
    if not DEMO:
        email, password = os.getenv("INITIAL_ADMIN_EMAIL"), os.getenv("INITIAL_ADMIN_PASSWORD")
        if email and password and len(password) >= 12 and not session.scalar(select(User.id).where(User.role == "admin")):
            session.add(User(email=email.strip().lower(), name="Administrator", password=passwords.hash(password), role="admin"))
            session.commit()
        return
    named_categories = {item.name: item for item in session.scalars(select(Category))}
    categories = [named_categories[name] for name, _, _ in CATALOG if name in named_categories]
    if len(categories) != len(CATALOG):
        raise RuntimeError("Restore the original demo category names before reseeding.")
    citizen = demo_user(session, "citizen", "Asha Mehta", "citizen")
    demo_user(session, "supervisor", "Samira Rao", "supervisor")
    demo_user(session, "admin", "Dev Shah", "admin")
    officers = {}
    for index, category in enumerate(categories):
        short = ("officer", "sanitation")[index] if index < 2 else f"department{index + 1}"
        officers[category.department_id] = demo_user(session, short, "Rohan Desai" if index == 0 else f"Demo Officer {index + 1}",
                                                     "officer", category.department_id)
    if session.scalar(select(Complaint.id).where(Complaint.synthetic.is_(True)).limit(1)):
        session.commit()
        return
    titles = (
        "Deep pothole on Market Road", "Overflowing rubbish near Pine Market", "Water pipe leak at Juniper Square",
        "Street lamp out by the library", "Blocked storm drain on Lotus Avenue", "Damaged bench at Civic Park",
    )
    for index, title in enumerate(titles):
        category = categories[index]
        repeats = 5 if index == 0 else 3
        for offset in range(repeats):
            row = submit(session, citizen, {
                "category_id": category.id, "title": title if offset == 0 else f"{title} · block {offset + 1}",
                "description": f"{title}. The issue affects daily access to the fictional neighbourhood.",
                "address": "Fictional Civic Ward service road", "ward": ["Lake Ward", "Garden Ward"][index % 2],
                "latitude": 19.073 + index * .014, "longitude": 72.877 + offset * .001,
                "priority": "Routine",
            }, {"source": "synthetic scenario"})
            if index == 0:
                evidence(session, row, [SimpleNamespace(file=io.BytesIO(illustrative_image()))], "before")
                if offset in (1, 2, 3):
                    row.demo_offset = row.deadline - now() + 10
            if offset == repeats - 1:
                officer = officers[category.department_id]
                photo = SimpleNamespace(file=io.BytesIO(illustrative_image(repaired=True)))
                transition(session, officer, row, Action(action="resolution", work="Restored access",
                           reason="Synthetic training scenario with a labelled illustration."), [photo])
                transition(session, citizen, row, Action(action="accept"), [])
    session.commit()
    evaluate_deadlines(session)

def reset(session):
    ids = select(Complaint.id).where(Complaint.synthetic.is_(True))
    for model in (Support, Notification, Audit, Evidence, Resolution):
        session.execute(delete(model).where(model.complaint_id.in_(ids)))
    session.execute(delete(Complaint).where(Complaint.synthetic.is_(True)))
    session.commit()
    populate(session)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.parse_args()
    with Session() as session:
        populate(session)
