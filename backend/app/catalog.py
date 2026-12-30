from sqlalchemy import select

from .models import Category, Department

LOCALITIES = ("Kothrud", "Shivajinagar", "Aundh", "Baner", "Hadapsar", "Katraj", "Warje",
              "Koregaon Park", "Viman Nagar", "Yerawada", "Kondhwa", "Deccan", "Bibwewadi",
              "Dhankawadi", "Sinhagad Road", "Pashan")

CATALOG = [
    ("Potholes and roads", "Road Maintenance", "pothole|broken road|road crater|asphalt|damaged pavement|road surface"),
    ("Garbage and sanitation", "Sanitation", "garbage|trash|rubbish|waste pickup|overflowing bins|litter"),
    ("Water supply", "Water Services", "water leakage|water pipe|no water|tap pressure|burst main|drinking water"),
    ("Streetlights", "Street Lighting", "streetlight|street lamp|dark street|lamp post|broken lighting|road lighting"),
    ("Drainage", "Drainage Services", "drainage|blocked drain|sewer overflow|flooding|storm drain|clogged gutter"),
    ("Public infrastructure", "Public Works", "public bench|damaged footbridge|park railing|public building|broken walkway|sidewalk barrier"),
    ("Electricity", "Electrical Services", "power outage|electricity|exposed wire|transformer|power lines|electrical fault"),
    ("Public safety", "Public Safety", "unsafe crossing|public safety|hazard|missing barrier|unsafe junction|danger to pedestrians"),
    ("Other civic issues", "Citizen Services", "general concern|civic assistance|public notice|citizen request|community issue|municipal information"),
]

def initialize_catalog(session):
    if session.scalar(select(Category.id).limit(1)):
        return
    for name, department, _ in CATALOG:
        row = Department(name=department)
        session.add(row)
        session.flush()
        session.add(Category(name=name, department_id=row.id))
    session.commit()
