import io
import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw, ImageEnhance
from sklearn.metrics import precision_recall_fscore_support

def labelled_metrics(expected, actual):
    precision, recall, f1, _ = precision_recall_fscore_support(expected, actual, average="binary", zero_division=0)
    return {"cases": len(expected), "precision": round(float(precision), 4),
            "recall": round(float(recall), 4), "f1": round(float(f1), 4)}

def image_fixture(index):
    image = Image.new("RGB", (120, 100), (21, 43, 58))
    draw = ImageDraw.Draw(image)
    for shape in range(5):
        x, y = (index * 17 + shape * 19) % 95, (index * 29 + shape * 7) % 73
        draw.rectangle((x, y, x + 20, y + 22), fill=(123 + shape * 12, 181 - shape * 12, 51 + shape * 11))
    return image

def upload(image, format="PNG"):
    stream = io.BytesIO()
    image.save(stream, format=format)
    stream.seek(0)
    return SimpleNamespace(file=stream)

def evaluate():
    from .catalog import CATALOG
    from .db import Base, ROOT, Session, engine
    from .ml import model
    from .models import Audit, Category, Complaint, Evidence, Resolution, User, now
    from .schemas import Action, Suggestion
    from .seed import populate
    from .workflow import audit, duplicates, evaluate_deadlines, evidence, file_data, submit, transition
    from .analytics import civic_lens
    from sqlalchemy import select
    from sklearn.metrics import accuracy_score, f1_score

    Base.metadata.create_all(engine)
    _, routing, test = model()
    rule_predictions = []
    for sentence, _ in test:
        matches = [category for category, _, terms in CATALOG if any(term in sentence for term in terms.split("|"))]
        rule_predictions.append(matches[0] if len(matches) == 1 else "Other civic issues")
    labels = [label for _, label in test]
    routing["keyword_accuracy"] = accuracy_score(labels, rule_predictions)
    routing["keyword_macro_f1"] = f1_score(labels, rule_predictions, average="macro")
    with Session() as session:
        populate(session)
        citizen = session.scalar(select(User).where(User.email == "citizen@civictrace.test"))
        officer = session.scalar(select(User).where(User.email == "officer@civictrace.test"))
        category = session.scalar(select(Category).where(Category.name == "Potholes and roads"))
        base = {"category_id": category.id, "title": "Large pothole beside Market Road", "description": "The asphalt road surface has a deep pothole.",
                "address": "Fictional evaluation road", "ward": "Lake Ward", "latitude": 19.073, "longitude": 72.877, "priority": "Routine"}
        row = submit(session, citizen, base, {})
        correct, predicted = [], []
        for title, latitude, same in (
            ("Large pothole beside Market Road", 19.073, True),
            ("Large pothole beside Market Road", 20.073, False),
            ("A deep pothole in the asphalt road surface", 19.074, True),
            ("The community library received a new window", 19.073, False),
            ("The asphalt road surface has a deep pothole", 19.073, True),
            ("A transformer is leaking oil", 19.07, False),
            ("Market Road deep pothole and asphalt damage", 19.072, True),
            ("Standing water from a blocked drainage pipe", 19.073, False),
        ):
            query = Suggestion(text=title, latitude=latitude, longitude=72.877, ward="Lake Ward", category_id=category.id)
            correct.append(same)
            predicted.append(any(match["id"] == row.id for match in duplicates(session, query)))
        duplicate_metrics = labelled_metrics(correct, predicted)

        image_labels, exact, screened = [], [], []
        for index in range(12):
            original = image_fixture(index)
            source = file_data(upload(original))
            for variant, fmt, label in (
                (original, "PNG", True),
                (ImageEnhance.Brightness(original).enhance(1.2), "JPEG", True),
                (image_fixture(index + 19), "PNG", False),
            ):
                candidate = file_data(upload(variant, fmt))
                same = source[2] == candidate[2]
                visual = (int(source[3], 16) ^ int(candidate[3], 16)).bit_count() <= 6
                image_labels.append(label)
                exact.append(same)
                screened.append(same or visual)
        session.commit()

        checked = []
        for index in range(12):
            trial = submit(session, citizen, {**base, "title": f"Evaluation pothole {index}"}, {})
            expected = index % 2 == 0
            if expected:
                trial.demo_offset = trial.deadline - now() + 5
            checked.append((trial.id, expected))
        session.commit()
        evaluate_deadlines(session)
        evaluate_deadlines(session)
        events = session.scalars(select(Audit).where(Audit.action == "escalated")).all()
        escalation_ok = sum(sum(item.complaint_id == key for item in events) == int(expected) for key, expected in checked)
        audits = session.scalars(select(Audit).where(Audit.action == "assigned")).all()
        ownership_ok = sum(any(event.complaint_id == key and event.details.get("department_id") for event in audits) for key, _ in checked)
        transition(session, officer, row, Action(action="resolution", work="Repaired", reason="Synthetic fixture"), [upload(image_fixture(32))])
        transition(session, citizen, row, Action(action="accept"), [])
        session.commit()
        closed = session.scalars(select(Complaint).where(Complaint.state == "Citizen Verified")).all()
        traceable = sum(
            session.scalar(select(Audit.id).where(Audit.complaint_id == item.id, Audit.action == "accept", Audit.actor_role == "citizen").limit(1)) is not None
            and session.scalar(select(Resolution.id).where(Resolution.complaint_id == item.id, Resolution.decision == "accept").limit(1)) is not None
            for item in closed
        )
        road_claims = session.scalars(select(Complaint).where(Complaint.department_id == officer.department_id)).all()
        alert_labels, alert_results = [], []
        for end in range(1, len(road_claims) + 1):
            subset = road_claims[:end]
            alert_labels.append(end >= 3 and sum(item.escalated_at is not None for item in subset) / end >= .30)
            alert_results.append(any("Recurring SLA breaches" in item["title"] for item in civic_lens(session, subset)))

        result = {
            "routing": routing, "duplicate_detection": duplicate_metrics,
            "escalation": {"cases": len(checked), "correct": escalation_ok},
            "evidence_exact": labelled_metrics(image_labels, exact),
            "evidence_exact_or_perceptual": labelled_metrics(image_labels, screened),
            "initial_ownership_traceability": {"cases": len(checked), "complete": ownership_ok},
            "closure_traceability": {"cases": len(closed), "complete": traceable},
            "pattern_threshold_conformance": labelled_metrics(alert_labels, alert_results),
            "manual_comparison": {
                "assumption": "Each due complaint needs one direct check and one escalation record if overdue.",
                "manual_checks": len(checked), "manual_escalation_entries": sum(expected for _, expected in checked),
                "automated_sweep_calls": 1, "automated_escalations": sum(item.complaint_id in {key for key, _ in checked} for item in events),
            },
        }
    engine.dispose()
    path = ROOT / "datasets" / "evaluation-results.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="civictrace-evaluation-") as directory:
        os.environ.update(DATABASE_URL="sqlite:///" + (Path(directory) / "evaluate.db").as_posix(),
                          APP_ENV="evaluation", DEMO_MODE="1", EVIDENCE_STORAGE="database")
        evaluate()
