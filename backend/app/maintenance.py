"""Read-only inventory by default. No API or startup caller."""
import argparse
import hashlib
import json
import os
from datetime import datetime, timezone

from sqlalchemy import delete, select, text

from .db import DEMO, SQLITE, Session, URL
from .demo_data import VERSION, install
from .models import Audit, Complaint, Evidence, Feedback, Notification, Resolution, Support
from .seed import accounts

CHILDREN = (Support, Notification, Feedback, Evidence, Audit, Resolution)


def inventory(session, ids=None):
    query = select(Complaint).order_by(Complaint.id)
    if ids is not None:
        query = query.where(Complaint.id.in_(ids))
    result = []
    for row in session.scalars(query):
        source = row.seed_key or ("legacy seed candidate" if row.prediction.get("source") == "synthetic scenario"
                                  else "unclassified – needs owner confirmation")
        result.append({"id": row.id, "source": source, "category_id": row.category_id,
                       "day": datetime.fromtimestamp(row.created_at, timezone.utc).date().isoformat(), "state": row.state})
    return result


def plan(session, ids):
    rows = inventory(session, ids)
    if len(rows) != len(set(ids)) or len(ids) != len(set(ids)):
        raise ValueError("Unknown or duplicated IDs")
    if any(row["source"].startswith(VERSION + "-") for row in rows):
        raise ValueError("Current fixtures cannot be removed by the one-time migration.")
    if session.scalar(select(Complaint.id).where(Complaint.id.in_(ids), Complaint.synthetic.is_(False))):
        raise ValueError("Refusing to delete non-demo records.")
    if session.scalar(select(Evidence.id).where(Evidence.complaint_id.in_(ids), Evidence.content.is_(None))):
        raise ValueError("Filesystem evidence requires a separate archival review.")
    affected = {model.__tablename__: list(session.scalars(select(model.id).where(
        model.complaint_id.in_(ids)).order_by(model.id))) for model in CHILDREN}
    existing = set(session.scalars(select(Complaint.seed_key).where(Complaint.seed_key.is_not(None))))
    additions = [f"{VERSION}-{i:03d}" for i in range(108) if f"{VERSION}-{i:03d}" not in existing]
    return {"complaints": rows, "related_ids": affected, "add_scenarios": additions}


def confirmation(report):
    target = [URL.host, URL.database, report]
    return hashlib.sha256(json.dumps(target, sort_keys=True).encode()).hexdigest()[:20]


def apply(session, ids, approval):
    if not DEMO or os.getenv("ISOLATED_DEMO") != "1":
        raise ValueError("Isolated demo required.")
    if SQLITE:
        session.execute(text("BEGIN IMMEDIATE"))
    else:
        session.execute(text("LOCK TABLE complaints, feedback, evidence_records, notifications, "
                             "resolutions, audit_events, complaint_support IN SHARE ROW EXCLUSIVE MODE"))
    report = plan(session, ids)
    if approval != confirmation(report):
        raise ValueError("Plan changed or missing approval. Run a new dry-run.")
    for model in CHILDREN:
        session.execute(delete(model).where(model.complaint_id.in_(ids)))
    session.execute(delete(Complaint).where(Complaint.id.in_(ids)))
    count = install(session, *accounts(session))
    if count != len(report["add_scenarios"]):
        raise ValueError("Unexpected fixture count")
    session.commit()
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["inventory", "dry-run", "apply"], default="inventory", nargs="?")
    parser.add_argument("--ids", type=int, nargs="+", default=[])
    parser.add_argument("--confirm")
    parser.add_argument("--backup-verified", action="store_true")
    args = parser.parse_args()
    with Session() as session:
        if args.mode == "apply":
            if not args.backup_verified or not args.confirm:
                parser.error("Verify a separate backup and supply the reviewed plan identifier.")
            print("Added", apply(session, args.ids, args.confirm), "scenarios.")
        else:
            session.execute(text("PRAGMA query_only=ON" if SQLITE else "SET TRANSACTION READ ONLY"))
            if args.mode == "inventory":
                print(json.dumps(inventory(session), indent=2))
            else:
                report = plan(session, args.ids)
                print(json.dumps(report, indent=2))
                print("Plan identifier", confirmation(report))
            session.rollback()
            if SQLITE:
                session.execute(text("PRAGMA query_only=OFF"))
