"""Pinned scenario templates for an isolated demo. Localities are not administrative wards."""
import io
from types import SimpleNamespace

from PIL import Image, ImageDraw
from sqlalchemy import select

from .catalog import LOCALITIES
from .models import Complaint, Department, Feedback, Notification, Resolution, now
from .reviews import TAGS
from .workflow import audit, complaint_code, evidence

VERSION = "pune-v2"
HOUR = 3600
CASES = [
    (("Deep pothole near the bus stop", "Broken pavement on the service road", "Loose asphalt at a turn"),
     "Two-wheelers swerve into the next lane to avoid the broken road surface.",
     "Filled the road cavity, compacted the base and sealed the asphalt.",
     "Please check the loose edge where the patch meets the road."),
    (("Overflowing bins at the market", "Missed waste collection", "Garbage on the footpath"),
     "Food waste has spread beyond the collection point and pedestrians step into traffic.",
     "Removed the accumulated waste and restored the collection route.",
     "A second pile is still blocking the footpath."),
    (("Leaking water main by the park", "Broken public tap", "Water pipeline joint leaking"),
     "Water pools around the supply line even after the morning distribution window.",
     "Replaced the joint and checked the line under pressure.",
     "Water is still seeping through after the supply starts."),
    (("Street lamps out along the lane", "Flickering light by the crossing", "Broken lamp fixture"),
     "Pedestrians returning from the bus stop cannot see the edge of the pavement after sunset.",
     "Replaced the fitting and tested it after sunset.", "The next pole on the same circuit is still dark."),
    (("Blocked stormwater drain", "Waterlogging at the crossing", "Overflow from a roadside drain"),
     "Rainwater has covered the kerb and carries silt across the pedestrian crossing.",
     "Removed the silt and tested flow through the inlet.", "Water still collects behind the grate."),
    (("Damaged public bench", "Broken metal railing", "Loose paving on the footpath"),
     "A sharp edge next to the walking route makes the approach unsafe for older visitors.",
     "Replaced the damaged section and secured the loose edges.", "The edge facing the walkway is still loose."),
    (("Open electrical cabinet", "Exposed power cable", "Damaged feeder box"),
     "The protective cover beside the path has come loose. Please isolate the area for inspection.",
     "An electrical crew isolated the supply and secured the enclosure.", "One of the panels remains open."),
    (("Missing pedestrian barrier", "Unsafe junction approach", "Damaged crossing sign"),
     "Children crossing during the morning rush have no clearly marked safe waiting area.",
     "Installed a barrier and restored the crossing markings.", "The approach from the bus stop is still exposed."),
    (("Unreadable civic notice board", "Missing public facility directions", "Damaged community information sign"),
     "Visitors have difficulty locating the public service entrance because directions are missing.",
     "Installed updated bilingual directions at the entrance.", "Directions from the other entrance are missing."),
]
CITIZENS = ("Nisha Bendre", "Arjun Kale", "Zoya Kulkarni", "Tanvi Gokhale", "Ravi Jadhav",
            "Meera Shah", "Kabir More", "Isha Pawar", "Om Patil", "Leela Joshi", "Aman Shaikh")
OFFICERS = ("Rohan Desai", "Sneha Kamat", "Amit Deshmukh", "Priya Bhosale", "Nikhil Karve",
            "Kavita Naik", "Vivek Shinde", "Anaya Kulkarni", "Irfan Inamdar")
COMMENTS = (
    "The repair is complete, but repeated follow-ups went unanswered.",
    "The work is done. The long wait made daily travel difficult.",
    "The problem is fixed. A clearer schedule would have helped.",
    "The crew explained the work and left the area tidy.",
    "The team responded quickly and kept us informed throughout.",
)
PLACES = ("market approach", "park entrance", "community centre", "bus stop", "library lane", "public square")


def diagram(index, repaired):
    if index == 0:
        from .seed import illustrative_image
        return illustrative_image(repaired)
    # Intentionally schematic and visibly labelled at every size.
    image = Image.new("RGB", (480, 320), "#102338")
    pen = ImageDraw.Draw(image)
    color = "#2dd4bf" if repaired else "#ffbc64"
    pen.text((24, 22), "SYNTHETIC DEMO / ILLUSTRATION", fill="white", font_size=18)
    pen.rectangle((26, 78, 452, 212), outline=color, width=4)
    pen.line([(46, 146), (189, 146), (228, 146 if repaired else 105), (253, 146 if repaired else 182),
              (295, 146), (432, 146)], fill=color, width=6)
    pen.text((24, 240), "AFTER / Work recorded" if repaired else "BEFORE / Issue reported", fill=color, font_size=20)
    pen.text((24, 273), CASES[index][0][0], fill="white", font_size=16)
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def install(session, categories, citizen, officers, supervisor):
    from .seed import demo_user
    people = [citizen] + [demo_user(session, f"pune{i}", name, "citizen") for i, name in enumerate(CITIZENS)]
    keys = set(session.scalars(select(Complaint.seed_key).where(Complaint.seed_key.is_not(None))))
    anchor = now()
    count = 0
    for i in range(108):
        index, scenario = i % 9, i // 9
        key = f"{VERSION}-{i:03d}"
        if key in keys:
            continue
        locality = LOCALITIES[(i * 7 + scenario * 2) % len(LOCALITIES)]
        place = PLACES[(index + scenario) % len(PLACES)]
        owner = people[(scenario + 3 * index) % len(people)] if scenario not in (0, 3, 7, 11) else citizen
        category = categories[index]
        titles, detail, fix, objection = CASES[index]
        title = titles[scenario % 3]
        if i == 0:
            title = "Deep pothole on Market Road near a bus stop"
            detail = "A deep pothole in the broken road and loose asphalt have forced buses to stop in the traffic lane."
        age = (2 + index, 18 + index * 3, 106 + index, 43 + index, 98 + index, 142 + index, 165 + index)[scenario] if scenario < 7 else (5 + (i * 31) % 84) * 24
        start = anchor - age * HOUR - i * 9
        dep = session.get(Department, category.department_id)
        officer = officers[dep.id]
        due = start + dep.sla_hours * HOUR
        row = Complaint(seed_key=key, synthetic=True, citizen_id=owner.id, category_id=category.id,
                        department_id=dep.id, officer_id=officer.id, title=f"{title} in {locality}",
                        description=f"{detail} The affected stretch is near the {place} in {locality}. Please inspect the site and share an update.",
                        address=f"Demo {place}, {locality}", ward=locality, priority="Urgent" if (i + index) % 4 == 0 else "Routine",
                        state="Submitted", created_at=start, original_deadline=due, deadline=due, prediction={"source": VERSION})
        session.add(row)
        session.flush()
        count += 1

        def step(at, action, actor, state, reason="", **details):
            if row.escalated_at is None and at >= due:
                row.escalated_at = due
                event = audit(session, row, "escalated", reason="SLA deadline exceeded",
                              details={"deadline": due, "original_deadline": due, "effective_time": due,
                                       "review_role": dep.escalation_role})
                event.timestamp = due
            event = audit(session, row, action, actor, reason, state, details)
            event.timestamp = at

        def attach(repaired, attempt=None, reuse=False):
            upload = SimpleNamespace(file=io.BytesIO(diagram(index, repaired and not reuse)))
            items = evidence(session, row, [upload], "after" if repaired else "before", attempt)
            for image in items:
                image.uploaded_at = attempt.submitted_at if attempt else row.created_at

        step(start, "submitted", owner, "Submitted")
        step(start + 60, "assigned", None, "Assigned", "Initial category routing",
             department_id=dep.id, officer_id=officer.id, deadline=due)
        if scenario in (0, 3, 4, 5, 7, 11):
            attach(False)
        if scenario in (2, 9):
            other = categories[(index + 1) % 9].department_id
            for hour, src, dst, reason in [(2, dep.id, other, "Check adjacent infrastructure before work begins."),
                                           (5, other, dep.id, "Inspection complete. Original team can proceed.")]:
                step(start + hour * HOUR, "transfer", officers[src], "Assigned", reason,
                     previous_department_id=src, previous_officer_id=officers[src].id, department_id=dst,
                     officer_id=officers[dst].id, deadline=due)
        if scenario:
            step(start + (6 if scenario in (2, 9) else 1) * HOUR + 60, "start", officer, "In Progress")
        if scenario >= 3:
            delay = 82 if scenario in (5, 6, 9) or (scenario == 8 and index % 2 == 0) else 17 + index
            at = start + delay * HOUR
            disputed = scenario in (4, 5, 6, 11)
            for number in range(2 if scenario == 11 else 1):
                attempt = Resolution(complaint_id=row.id, officer_id=officer.id, action="Follow-up repair" if number else "Site work completed",
                                     remarks=fix, submitted_at=at)
                session.add(attempt)
                session.flush()
                attach(True, attempt, reuse=disputed and not number)
                step(at, "resolution", officer, "Awaiting Citizen Verification", fix, resolution_id=attempt.id)
                if scenario == 3:
                    break
                at += 7 * HOUR
                reject = disputed and not number
                attempt.decision = "reject" if reject else "accept"
                attempt.decision_at = at
                attempt.reason = objection if reject else ""
                step(at, attempt.decision, owner, "Disputed" if reject else "Citizen Verified",
                     attempt.reason, resolution_id=attempt.id)
                if not reject:
                    row.closed_at = at
                    if scenario != 7:
                        rating = (2 if index % 3 else 1) if delay > 72 else (3 + (i + scenario) % 3)
                        tags = [TAGS[4], TAGS[5]] if rating <= 2 else [TAGS[7]] if rating == 3 else [TAGS[1], TAGS[2 if rating == 4 else 0]]
                        at += 900
                        review = Feedback(complaint_id=row.id, resolution_id=attempt.id, citizen_id=owner.id,
                                          department_id=dep.id, rating=rating, tags=tags, comment=COMMENTS[rating - 1],
                                          dimensions={"quality": min(5, rating + 1), "timeliness": rating},
                                          created_at=at, updated_at=at)
                        session.add(review)
                        session.flush()
                        step(at, "feedback_submitted", owner, row.state, feedback_id=review.id, rating=rating)
                    break
                if scenario == 4:
                    break
                at += 4 * HOUR
                if scenario == 6:
                    row.closed_at = at
                    step(at, "close", supervisor, "Supervisor Closed", "Separate site inspection confirmed completion despite the dispute.")
                elif scenario in (5, 11):
                    step(at, "reopen", supervisor, "Reopened", "Inspect the remaining issue and submit fresh evidence.")
                    at += 12 * HOUR
        session.add(Notification(user_id=owner.id, complaint_id=row.id, event_key=f"seed-{key}",
                                 message=f"{complaint_code(row)} · {row.state} · Synthetic demo",
                                 created_at=row.closed_at or (at if scenario >= 3 else start + 60), read=scenario >= 6))
    return count
