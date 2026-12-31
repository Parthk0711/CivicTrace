from collections import Counter, defaultdict
from datetime import datetime, timezone
from statistics import mean

from sqlalchemy import select
from sqlalchemy.orm import defer

from .models import Audit, Category, Complaint, Department, Evidence, Resolution, now
from .workflow import CLOSED
from .reviews import satisfaction
from .catalog import LOCALITIES

MINIMUM = 3
PUBLIC_WARDS = {*LOCALITIES, "Lake Ward", "Garden Ward", *(f"Ward {number}" for number in range(1, 251))}

def public_summary(session, filters):
    query = select(Complaint)
    if filters.get("ward") and filters["ward"] not in PUBLIC_WARDS:
        filters = {**filters, "ward": "__suppressed_ward__"}
    for name in ("category_id", "department_id", "ward"):
        if filters.get(name):
            query = query.where(getattr(Complaint, name) == filters[name])
    for key, operator in (("after", Complaint.created_at.__ge__), ("before", Complaint.created_at.__lt__)):
        if filters.get(key):
            query = query.where(operator(filters[key]))
    rows = session.scalars(query).all()
    if any(filters.values()) and len(rows) < MINIMUM:
        rows = []
    departments = dict(session.execute(select(Department.id, Department.name)).all())
    categories = dict(session.execute(select(Category.id, Category.name)).all())
    counts = Counter(row.state for row in rows)
    closed = [row for row in rows if row.closed_at and row.state!="Withdrawn"]
    by_department = defaultdict(list)
    for row in rows:
        by_department[row.department_id].append(row)
    performance = []
    for department_id, group in sorted(by_department.items()):
        if len(group) < MINIMUM:
            continue
        verified = sum(row.state == "Citizen Verified" for row in group)
        measured = [row for row in group if row.state!="Withdrawn" and (row.closed_at or row.deadline <= now() + row.demo_offset)]
        on_time = sum(bool(row.closed_at and row.closed_at + row.demo_offset <= row.deadline) for row in measured)
        performance.append({"department": departments[department_id], "count": len(group), "verified": verified,
                            "verification_rate": verified / len(group), "sla_sample": len(measured),
                            "sla_compliance": on_time / len(measured) if measured else None})
    return {
        "satisfaction": satisfaction(session, rows, departments, MINIMUM),
        "total": len(rows), "open": sum(row.state not in CLOSED for row in rows),
        "verified": counts["Citizen Verified"], "supervisor_closed": counts["Supervisor Closed"],
        "overdue": sum(row.state not in CLOSED and row.deadline <= now() + row.demo_offset for row in rows),
        "escalated": sum(row.escalated_at is not None for row in rows),
        "average_resolution_hours": round(mean((row.closed_at - row.created_at) / 3600 for row in closed), 2) if closed else None,
        "closed_sample": len(closed), "departments": performance,
        "categories": groups(categories[key] for key in (row.category_id for row in rows)),
        "wards": groups(row.ward for row in rows if row.ward in PUBLIC_WARDS),
        "months": groups(datetime.fromtimestamp(row.created_at, timezone.utc).strftime("%Y-%m") for row in rows),
        "minimum_group_size": MINIMUM,
        "includes_synthetic": any(row.synthetic for row in rows),
    }

def groups(items):
    return [{"name": key, "count": count} for key, count in sorted(Counter(items).items()) if count >= MINIMUM]

def civic_lens(session, rows):
    ids = [row.id for row in rows]
    department_names = dict(session.execute(select(Department.id, Department.name)).all())
    category_names = dict(session.execute(select(Category.id, Category.name)).all())
    audits = session.scalars(select(Audit).where(Audit.complaint_id.in_(ids))).all()
    photos = session.scalars(select(Evidence).options(defer(Evidence.content)).where(
        Evidence.complaint_id.in_(ids), Evidence.kind == "after"
    )).all()
    attempts = session.scalars(select(Resolution).where(Resolution.complaint_id.in_(ids))).all()
    alerts = []

    def flag(title, value, sample, threshold, action, unit=""):
        if sample >= MINIMUM and value >= threshold:
            alerts.append({"title": title, "value": round(value, 2), "sample": sample,
                           "threshold": threshold, "unit": unit, "action": action})

    for department_id in {row.department_id for row in rows}:
        group = [row for row in rows if row.department_id == department_id]
        label = department_names[department_id]
        flag(f"Recurring SLA breaches · {label}", sum(row.escalated_at is not None for row in group) / len(group),
             len(group), .30, "Compare workload, handoffs and staffing during the affected periods.", "ratio")
        hours = [(row.closed_at - row.created_at) / 3600 for row in group if row.closed_at]
        if hours:
            flag(f"Long resolution times · {label}", mean(hours), len(hours), 96,
                 "Review the longest completed timelines.", "hours")
    decided = [row for row in attempts if row.decision]
    for officer in {row.officer_id for row in decided}:
        group = [row for row in decided if row.officer_id == officer]
        flag(f"High dispute rate · officer #{officer}", sum(row.decision == "reject" for row in group) / len(group),
             len({row.complaint_id for row in group}), .40, "Sample the rejected attempts and compare original evidence.", "ratio")
    for key, label, action in (
        ("transfer", "Repeated departmental transfers", "Check the first assignment and each transfer reason."),
        ("reopen", "Repeated supervisory reopenings", "Review earlier attempts and clarify closure requirements."),
    ):
        counts = Counter(row.complaint_id for row in audits if row.action == key)
        flag(label, sum(count >= 2 for count in counts.values()), len(rows), 1, action, "complaints")
    reuse = {row.complaint_id for row in photos if "Possible cross-complaint image reuse." in row.checks["warnings"]}
    flag("Repeated resolution evidence", len(reuse), len({row.complaint_id for row in photos}), 1,
         "Compare the flagged uploads alongside their timestamps.", "complaints")
    for column, labels, title in (("category_id", category_names, "Recurring category"), ("ward", {}, "Locality hotspot")):
        for value, number in Counter(getattr(row, column) for row in rows).items():
            flag(f"{title} · {labels.get(value, value)}", number, len(rows), MINIMUM,
                 "Review the underlying complaints for a common cause.", "complaints")
    return alerts
