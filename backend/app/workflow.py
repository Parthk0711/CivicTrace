import hashlib
import io
import os
import uuid
from datetime import datetime, timezone
from math import asin, cos, radians, sin, sqrt

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import or_, select, update

from .auth import require
from .db import DEMO, ROOT
from .ml import similarities
from .resources import heavy_work
from .models import Audit, Category, Complaint, Department, Evidence, Notification, Resolution, User, now

CLOSED = ("Citizen Verified", "Supervisor Closed", "Withdrawn")
ACTIVE = ("Assigned", "In Progress", "Reopened")
IMAGE_LIMIT = 4 * 1024 * 1024
IMAGE_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}

def complaint_code(row):
    year = datetime.fromtimestamp(row.created_at, timezone.utc).year
    return f"CT-{year}-{row.id:04d}"

def serialize(row, skip=()):
    return {column.key: getattr(row, column.key) for column in row.__table__.columns if column.key not in skip}

def scope(user):
    if user.role == "citizen":
        return Complaint.citizen_id == user.id
    if user.role == "officer":
        return Complaint.department_id == user.department_id if user.department_id else Complaint.id < 0
    return Complaint.id > 0

def lookup(session, user, complaint_id, lock=False):
    query = select(Complaint).where(Complaint.id == complaint_id, scope(user))
    if lock:
        # The SQLite write transaction serializes decisions before the state is read.
        from .db import SQLITE
        if SQLITE:
            session.execute(update(Complaint).where(Complaint.id == complaint_id, scope(user)).values(id=Complaint.id))
        query = query.with_for_update()
    complaint = session.scalar(query.execution_options(populate_existing=True))
    if not complaint:
        raise HTTPException(404, "Complaint not found.")
    return complaint

def audit(session, complaint, action, actor=None, reason="", state=None, details=None):
    event = Audit(complaint_id=complaint.id, action=action, previous=complaint.state,
                  state=state or complaint.state, actor_id=actor.id if actor else None,
                  actor_role=actor.role if actor else "system", reason=reason, details=details or {})
    complaint.state = event.state
    session.add(event)
    session.flush()
    return event

def notify(session, complaint, event, message=None, roles=()):
    from .letters import TITLES
    from .mail import workflow_mail
    action = event.action
    if action == "note":
        return
    targets = {complaint.citizen_id}
    if complaint.officer_id:
        targets.add(complaint.officer_id)
    review = set(roles)
    flagged = event.details.get("flagged", False)
    if action in ("reject", "escalated", "officer_role_changed") or flagged or not complaint.officer_id:
        review.update(("supervisor", "admin"))
    if action == "assigned":
        review.add("admin")
    if review:
        targets.update(session.scalars(select(User.id).where(User.role.in_(review))))
    key = f"audit-{event.id}"
    category, tone = "updates", "info"
    if action in ("assigned", "transfer", "reassign"):
        category = "assignments"
    if action in ("reject", "resolution", "accept", "close", "reopen"):
        category, tone = "resolutions", "attention"
    if action in ("accept", "feedback_submitted", "feedback_edited"):
        tone = "success"
    if action in ("escalated", "officer_role_changed", "reject") or flagged:
        category, tone = "alerts", "urgent"
    text = message or f"{complaint_code(complaint)} · {TITLES.get(action, action)}"
    if flagged:
        text += " · ProofGate review"
    if not complaint.officer_id:
        text += " · Assignment required"
    for uid in targets:
        session.add(Notification(user_id=uid, complaint_id=complaint.id, event_key=key,
                                 message=text[:300], category=category, tone=tone))
    workflow_mail(session, complaint, targets, key, action, event.id, flagged)


def staff(session, department_id):
    return session.scalar(select(User.id).where(User.role == "officer", User.department_id == department_id).order_by(User.id))

def submit(session, user, data, prediction):
    require(user, "citizen")
    data = data.copy()
    category = session.get(Category, data.pop("category_id"))
    if not category:
        raise HTTPException(422, "Choose a valid category.")
    department = session.get(Department, category.department_id)
    start = now()
    deadline = start + department.sla_hours * 3600
    complaint = Complaint(**data, citizen_id=user.id, category_id=category.id, department_id=department.id,
                          officer_id=staff(session, department.id), created_at=start, deadline=deadline,
                          original_deadline=deadline, synthetic=DEMO, prediction=prediction, state="Submitted")
    session.add(complaint)
    session.flush()
    audit(session, complaint, "submitted", user)
    assignment = audit(session, complaint, "assigned", reason="Initial category routing", state="Assigned",
                       details={"department_id": department.id, "officer_id": complaint.officer_id, "deadline": deadline})
    notify(session, complaint, assignment, f"{complaint_code(complaint)} submitted and assigned to {department.name}.")
    return complaint

def file_data(upload, context=None):
    with heavy_work:
        return decode_image(upload, context)


def decode_image(upload, context=None):
    import imagehash
    from .vision import assess, reject
    blob = upload.file.read(IMAGE_LIMIT + 1)
    if not blob or len(blob) > IMAGE_LIMIT:
        reject("REJECTED_INVALID_FILE")
    try:
        with Image.open(io.BytesIO(blob), formats=list(IMAGE_TYPES)) as source:
            if source.width * source.height > 16_000_000 or max(source.size) > 10000 or getattr(source, "is_animated", False):
                reject("REJECTED_INVALID_FILE")
            if source.format == "JPEG" and not blob.rstrip().endswith(bytes.fromhex("ffd9")):
                reject("REJECTED_INVALID_FILE")
            source.verify()
        with Image.open(io.BytesIO(blob), formats=list(IMAGE_TYPES)) as source:
            metadata = source.getexif()
            exif = metadata.get_ifd(34665) if 34665 in metadata else metadata
            captured, offset = exif.get(36867), exif.get(36881)
            when = None
            if isinstance(captured, str) and isinstance(offset, str):
                try:
                    when = int(datetime.strptime(captured + offset, "%Y:%m:%d %H:%M:%S%z").timestamp())
                except (OverflowError, ValueError, OSError):
                    pass
            if context and any(marker in str(source.info.get(key, "")).lower()
                               for key in ("parameters", "Software", "Description", "workflow")
                               for marker in ("stable diffusion", "midjourney", "comfyui", "negative prompt:")):
                context[3].append("EDIT_METADATA")
            if source.format == "JPEG":
                source.draft("RGB", (1600, 1600))
            source.load()
            source.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
            ImageOps.exif_transpose(source, in_place=True)
            if "A" in source.getbands() or "transparency" in source.info:
                rgba = source.convert("RGBA")
                image = Image.new("RGB", source.size, "white")
                image.paste(rgba, mask=rgba.getchannel("A"))
            else:
                image = source.convert("RGB")
            image.info.clear()
        if context:
            assess(image, *context)
        digest = str(imagehash.phash(image))
        cleaned = io.BytesIO()
        image.save(cleaned, format="JPEG", quality=90)
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError,
            IndexError, TypeError, OverflowError, EOFError):
        reject("REJECTED_INVALID_FILE")
    if cleaned.tell() > IMAGE_LIMIT:
        reject("REJECTED_INVALID_FILE")
    return cleaned.getvalue(), "image/jpeg", hashlib.sha256(blob).hexdigest(), digest, when


def evidence(session, complaint, uploads, kind, resolution=None, prepared=None):
    if len(uploads) > 4:
        raise HTTPException(422, "Upload at most four images per action.")
    if kind == "after" and not uploads:
        raise HTTPException(422, "Attach at least one resolution photograph.")
    screened = prepared is not None
    if prepared is None:
        prepared = [file_data(upload) for upload in uploads]
    files = []
    storage = os.getenv("EVIDENCE_STORAGE", "database")
    from .db import PRODUCTION
    if PRODUCTION and storage != "database":
        raise RuntimeError("Production evidence must use persistent database storage.")
    for part in prepared:
        blob, media, sha, phash, when = part[:5]
        warnings, passed = [], ["Supported image type", "Within size limits", "Image decoded"]
        candidates = session.execute(select(Evidence.complaint_id, Evidence.kind, Evidence.sha256, Evidence.phash)
                                     .execution_options(yield_per=200))
        exact = similar = cross_complaint = original_match = False
        for row in candidates:
            same = row.sha256 == sha
            close = (int(row.phash, 16) ^ int(phash, 16)).bit_count() <= 6
            exact |= same
            similar |= close
            cross_complaint |= close and row.complaint_id != complaint.id
            original_match |= same and row.complaint_id == complaint.id and row.kind == "before"
        if exact:
            warnings.append("An identical image was previously uploaded.")
        elif similar:
            warnings.append("A previous upload looks similar. Compare the photographs manually.")
        if cross_complaint:
            warnings.append("Possible cross-complaint image reuse.")
        if kind == "after" and original_match:
            warnings.append("The resolution image matches an original complaint image.")
        if not similar:
            passed.append("No exact or perceptual match found")
        if when is not None:
            if when > now() + 3600 or (kind == "after" and when < complaint.created_at):
                warnings.append("Embedded capture time is inconsistent with the complaint timeline.")
            else:
                passed.append("Embedded capture time is consistent")
        checks = {"performed": ["type", "size", "SHA-256", "64-bit perceptual hash", "cross-complaint reuse", "capture timestamp"],
                  "passed": passed, "warnings": warnings, "timestamp_available": when is not None,
                  "recommendation": "Inspect the original and resolution images together." if warnings else "Review the proposed action and images."}
        if screened:
            info = part[5]
            checks.update({"category":info["category"], "location":{"ward":complaint.ward,
                "latitude":complaint.latitude, "longitude":complaint.longitude}, "flags":info["flags"]})
            warnings.extend(info["flags"])
            checks["performed"].extend(["resolution and exposure", "contrast and sharpness", "TinyCLIP relevance"])
            passed.append("Image quality acceptable.")
            if info["compared"]:
                checks["performed"].append("Before and after scene comparison")
            if not info["flags"]:
                passed.append("Evidence relevant to complaint.")
            checks["decision"] = "REVIEW" if info["flags"] else "ACCEPTED"
        key = uuid.uuid4().hex
        if storage == "filesystem":
            directory = ROOT / "evidence"
            directory.mkdir(exist_ok=True)
            (directory / key).write_bytes(blob)
        row = Evidence(complaint_id=complaint.id, resolution_id=resolution.id if resolution else None,
                       kind=kind, sha256=sha, phash=phash, media_type=media, storage_key=key,
                       content=None if storage == "filesystem" else blob, checks=checks)
        session.add(row)
        session.flush()
        if screened and kind == "before":
            from .models import OriginalPhoto
            session.add(OriginalPhoto(evidence_id=row.id,source=part[6]))
        files.append(row)
    return files

def verification_start(session, attempt):
    # Time spent waiting for a supervisor must not consume the citizen's response window.
    approvals = session.scalars(select(Audit).where(
        Audit.complaint_id == attempt.complaint_id, Audit.action == "approve_resolution",
        Audit.timestamp >= attempt.submitted_at).order_by(Audit.id.desc()))
    return next((event.timestamp for event in approvals
                 if event.details.get("resolution_id") == attempt.id), attempt.submitted_at)


def latest_resolution(session, complaint):
    return session.scalar(select(Resolution).where(Resolution.complaint_id == complaint.id).order_by(Resolution.id.desc()))

def transition(session, user, complaint, data, uploads):
    action = data.action
    reason = data.reason.strip()
    state = complaint.state
    next_state = state
    details = {}
    prepared = None
    if uploads and action in ("supplement", "reject"):
        require(user, "citizen")
        from .vision import screen
        prepared = screen(session, user, session.get(Category, complaint.category_id).name,
                          complaint.title + " " + complaint.description, uploads, before=action == "supplement", persist=True)
    if action in ("start", "progress", "note", "clarification", "transfer", "resolution", "recategorize"):
        require(user, "officer")
        if state not in ACTIVE:
            raise HTTPException(409, "This complaint is outside the active officer workflow.")
        if complaint.officer_id not in (None, user.id):
            raise HTTPException(403, "Only the assigned officer can update this complaint.")
        if action == "progress" and complaint.officer_id != user.id:
            raise HTTPException(403, "Only the assigned officer can publish an update.")
        if action == "start":
            complaint.officer_id = user.id
            next_state = "In Progress"
        elif action == "transfer":
            department = session.get(Department, data.department_id) if data.department_id else None
            if not department or department.id == complaint.department_id or not reason:
                raise HTTPException(422, "Choose a different department and provide a reason.")
            details = {"previous_department_id": complaint.department_id, "previous_officer_id": complaint.officer_id,
                       "department_id": department.id, "officer_id": staff(session, department.id), "deadline": complaint.deadline}
            complaint.department_id = department.id
            complaint.officer_id = details["officer_id"]
            next_state = "Assigned"
        elif action == "recategorize":
            category = session.get(Category, data.category_id) if data.category_id else None
            if not category or not reason:
                raise HTTPException(422, "Choose a category and provide a reason.")
            details = {"previous_category_id": complaint.category_id, "category_id": category.id}
            complaint.category_id = category.id
        elif action == "resolution":
            if not reason or not data.work.strip() or not uploads:
                raise HTTPException(422, "Provide an action, remarks and at least one photograph.")
            if complaint.officer_id != user.id:
                raise HTTPException(403, "Only the assigned officer can propose a resolution.")
            from .vision import screen
            prepared = screen(session,user,session.get(Category,complaint.category_id).name,
                              complaint.title+" "+complaint.description,uploads,resolution=complaint,
                              review=data.request_review,persist=True)
            attempt = Resolution(complaint_id=complaint.id, officer_id=user.id, action=data.work.strip(), remarks=reason)
            session.add(attempt)
            session.flush()
            submitted = evidence(session, complaint, uploads, "after", attempt, prepared)
            details["flagged"] = any(item.checks["warnings"] for item in submitted)
            details["resolution_id"] = attempt.id
            if any(item.checks["flags"] for item in submitted):
                next_state = "Resolution review"
                action = "resolution_review"
            else:
                next_state = "Awaiting Citizen Verification"
        elif not reason:
            raise HTTPException(422, "Enter a note or a clarification request.")
    elif action == "withdraw":
        require(user, "citizen")
        if state not in ACTIVE or not reason:
            raise HTTPException(422,"Provide a reason to withdraw an active complaint.")
        complaint.closed_at = now()
        next_state = "Withdrawn"
    elif action in ("accept", "reject"):
        require(user, "citizen")
        if state != "Awaiting Citizen Verification":
            raise HTTPException(409, "This complaint is not awaiting verification.")
        if action == "reject" and not reason:
            raise HTTPException(422, "Explain why the proposed resolution did not address the issue.")
        attempt = latest_resolution(session, complaint)
        attempt.decision = action
        attempt.decision_at = now()
        attempt.reason = reason
        details["resolution_id"] = attempt.id
        if action == "accept":
            next_state = "Citizen Verified"
            complaint.closed_at = now()
        else:
            next_state = "Disputed"
            evidence(session, complaint, uploads, "dispute", attempt, prepared)
    elif action == "supplement":
        require(user, "citizen")
        if state in CLOSED or (not uploads and not reason):
            raise HTTPException(422, "An open complaint and additional information are required.")
        evidence(session, complaint, uploads, "before", prepared=prepared)
    else:
        require(user, "supervisor")
        if state in CLOSED or not reason:
            raise HTTPException(422, "An open complaint and a reason are required.")
        if action == "approve_resolution":
            if state != "Resolution review":
                raise HTTPException(409,"No resolution pending supervisor review.")
            attempt = latest_resolution(session, complaint)
            details = {"resolution_id":attempt.id, "supervisor_approved":True}
            audit(session, complaint, "approve_resolution",user,reason,details=details)
            action = "resolution"
            next_state = "Awaiting Citizen Verification"
        elif action == "reopen":
            if state not in ("Disputed", "Awaiting Citizen Verification", "Resolution review"):
                raise HTTPException(409, "Only disputed or pending resolutions can be reopened.")
            if state == "Resolution review":
                attempt = latest_resolution(session,complaint)
                attempt.decision, attempt.reason, attempt.decision_at = "returned", reason, now()
                details["resolution_id"] = attempt.id
            next_state = "Reopened"
        elif action == "close":
            department = session.get(Department, complaint.department_id)
            attempt = latest_resolution(session, complaint)
            eligible = state == "Disputed" or (
                state == "Awaiting Citizen Verification" and attempt and
                now() >= verification_start(session, attempt) + department.verification_hours * 3600
            )
            if not eligible:
                raise HTTPException(409, "Supervisory closure requires a dispute or an expired verification period.")
            next_state = "Supervisor Closed"
            complaint.closed_at = now()
        elif action == "reassign":
            officer = session.get(User, data.officer_id) if data.officer_id else None
            if not officer or officer.role != "officer" or officer.department_id != complaint.department_id:
                raise HTTPException(422, "Select an officer in the complaint's current department.")
            details = {"previous_officer_id": complaint.officer_id, "officer_id": officer.id, "department_id": complaint.department_id}
            complaint.officer_id = officer.id
        elif action == "deadline":
            if not data.deadline or data.deadline <= now():
                raise HTTPException(422, "Enter a future deadline.")
            details = {"previous_deadline": complaint.deadline, "deadline": data.deadline}
            complaint.deadline = data.deadline
        else:
            raise HTTPException(422, "Unknown action.")
    if uploads and data.action not in ("resolution", "reject", "supplement"):
        raise HTTPException(422, "This action cannot attach images.")
    event = audit(session, complaint, action, user, reason, next_state, details)
    notify(session, complaint, event)
    previous_officer = details.get("previous_officer_id")
    if previous_officer and previous_officer != complaint.officer_id:
        session.add(Notification(user_id=previous_officer, complaint_id=complaint.id,
                                 event_key=f"audit-{event.id}", message=f"{complaint_code(complaint)} was reassigned."))

def evaluate_deadlines(session):
    timestamp = now()
    breached = session.scalars(select(Complaint).where(
        Complaint.state.not_in(CLOSED), Complaint.escalated_at.is_(None),
        Complaint.deadline <= timestamp + Complaint.demo_offset,
    ).order_by(Complaint.id)).all()
    escalations = 0
    for complaint in breached:
        result = session.execute(update(Complaint).where(
            Complaint.id == complaint.id, Complaint.escalated_at.is_(None), Complaint.state.not_in(CLOSED),
            Complaint.deadline <= timestamp + Complaint.demo_offset,
        ).values(escalated_at=timestamp))
        if not result.rowcount:
            continue
        session.refresh(complaint)
        department = session.get(Department, complaint.department_id)
        event = audit(session, complaint, "escalated", reason="SLA deadline exceeded",
                      details={"deadline": complaint.deadline, "original_deadline": complaint.original_deadline,
                               "effective_time": timestamp + complaint.demo_offset, "review_role": department.escalation_role})
        notify(session, complaint, event, f"{complaint_code(complaint)} breached its SLA and was escalated.",
               (department.escalation_role,))
        escalations += 1
    upcoming = session.scalars(select(Complaint).where(Complaint.state.not_in(CLOSED), Complaint.deadline > timestamp,
                                                        Complaint.deadline <= timestamp + 86400)).all()
    waiting = session.scalars(select(Complaint).where(Complaint.state == "Awaiting Citizen Verification")).all()
    latest = {}
    if waiting:
        for item in session.scalars(select(Resolution).where(Resolution.complaint_id.in_(
                [row.id for row in waiting])).order_by(Resolution.id)):
            latest[item.complaint_id] = item
    for complaint in dict.fromkeys(upcoming + waiting):
        if complaint in upcoming:
            enqueue_reminder(session, complaint, f"deadline-{complaint.id}-{complaint.deadline}", "The resolution deadline is within 24 hours.", ("supervisor",))
        if complaint in waiting:
            attempt = latest.get(complaint.id)
            start = verification_start(session, attempt) if attempt else None
            if start is not None and timestamp >= start + 86400:
                department = session.get(Department, complaint.department_id)
                expired = timestamp >= start + department.verification_hours * 3600
                key = f"verification-{attempt.id}-{'expired' if expired else 'reminder'}"
                enqueue_reminder(session, complaint, key, "Review the proposed resolution.",
                                 ("supervisor",) if expired else ())
    session.commit()
    return escalations

def enqueue_reminder(session, complaint, key, message, roles=()):
    from .db import SQLITE
    if SQLITE:
        from sqlalchemy.dialects.sqlite import insert
    else:
        from sqlalchemy.dialects.postgresql import insert
    recipients = {complaint.citizen_id}
    if complaint.officer_id:
        recipients.add(complaint.officer_id)
    if roles:
        recipients.update(session.scalars(select(User.id).where(User.role.in_(roles))))
    inserted = session.scalars(insert(Notification).values([
        {"user_id": user_id, "complaint_id": complaint.id, "event_key": key, "message": message,
         "created_at": now(), "read": False, "category": "alerts", "tone": "attention"} for user_id in recipients
    ]).on_conflict_do_nothing(index_elements=["user_id", "event_key"]).returning(Notification.user_id)).all()
    if inserted:
        from .mail import workflow_mail
        workflow_mail(session, complaint, inserted, key, "verification" if key.startswith("verification") else "reminder")

def distance_km(a, b, c, d):
    x, y = radians(c - a), radians(d - b)
    term = sin(x / 2) ** 2 + cos(radians(a)) * cos(radians(c)) * sin(y / 2) ** 2
    return 12742 * asin(sqrt(min(1, term)))

def duplicates(session, data):
    query = select(Complaint).where(Complaint.created_at >= now() - 30 * 86400, Complaint.state.not_in(CLOSED))
    if data.category_id:
        query = query.where(Complaint.category_id == data.category_id)
    candidates = session.scalars(query.order_by(Complaint.created_at.desc()).limit(300)).all()
    scores = similarities(data.text, [f"{row.title} {row.description}" for row in candidates])
    matches = []
    for row, score in zip(candidates, scores):
        coords = (data.latitude, data.longitude, row.latitude, row.longitude)
        distance = distance_km(*coords) if all(value is not None for value in coords) else None
        same_ward = bool(data.ward and row.ward.casefold() == data.ward.casefold())
        nearby = (distance <= 1) if distance is not None else same_ward
        if (score < (.30 if nearby else .62)) or (distance is not None and distance > 3):
            continue
        matches.append({"id": row.id, "reference": complaint_code(row), "similarity": round(score, 3),
                        "reasons": ["Filed within 30 days", "Similar issue text"] + (["Nearby location"] if nearby else [])})
    return sorted(matches, key=lambda row: row["similarity"], reverse=True)[:5]
