import argparse
import io
import os


from PIL import Image, ImageDraw
from sqlalchemy import select

from .auth import hosted_demo_passwords, passwords
from .catalog import CATALOG, initialize_catalog
from .db import DEMO, PRODUCTION, Session
from .models import Category, Complaint, User
from .workflow import evaluate_deadlines
from .demo_data import install, OFFICERS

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
    actors = accounts(session)
    if not session.scalar(select(Complaint.id).limit(1)):
        install(session, *actors)
    session.commit()
    evaluate_deadlines(session)


def accounts(session):
    named_categories = {item.name: item for item in session.scalars(select(Category))}
    categories = [named_categories[name] for name, _, _ in CATALOG if name in named_categories]
    if len(categories) != len(CATALOG):
        raise RuntimeError("Restore the original demo category names before reseeding.")
    citizen = demo_user(session, "citizen", "Asha Mehta", "citizen")
    supervisor = demo_user(session, "supervisor", "Samira Rao", "supervisor")
    demo_user(session, "admin", "Dev Shah", "admin")
    officers = {}
    for index, category in enumerate(categories):
        short = ("officer", "sanitation")[index] if index < 2 else f"department{index + 1}"
        officers[category.department_id] = demo_user(session, short, OFFICERS[index],
                                                     "officer", category.department_id)
    return categories, citizen, officers, supervisor


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.parse_args()
    with Session() as session:
        populate(session)
