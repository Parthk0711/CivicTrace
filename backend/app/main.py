import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import ValidationError
from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError, InterfaceError, OperationalError, TimeoutError as PoolTimeout
from sqlalchemy.orm import defer

from .analytics import civic_lens, public_summary
from .auth import Credentials, Registration, current_user, limited, login, profile, register, require
from .db import DEMO, PRODUCTION, ROOT, Session, database
from .ml import predict
from .vision import screen
from . import turnstile, accounts, mail, reports, proof
from .reviews import Review, own_review, save_review, satisfaction
from .models import Feedback, AdminHistory, Challenge
from .models import Audit, Category, Complaint, Department, Evidence, Notification, RateLimit, Resolution, Support, User, now
from .schemas import Action, CategoryInput, DepartmentInput, RoleInput, Submission, Suggestion
from .workflow import (CLOSED, audit, complaint_code, duplicates, evaluate_deadlines, evidence, lookup,
                       scope, serialize, submit, transition, verification_start)

def sweep(startup=False):
    with Session() as session:
        session.info["suppress_mail"] = startup
        evaluate_deadlines(session)
        session.execute(update(Challenge).where(Challenge.password_hash.is_not(None),
                        Challenge.issued < now()-86400).values(password_hash=None, used=True))
        session.execute(delete(RateLimit).where(RateLimit.expires < now() - 3600))
        session.commit()

async def clock_task():
    while True:
        try:
            await asyncio.to_thread(sweep)
        except Exception:
            logging.getLogger(__name__).exception("TraceClock sweep failed")
        await asyncio.sleep(30)

@asynccontextmanager
async def lifespan(_):
    if PRODUCTION:
        # Complete overdue work before the first request after a cold start.
        await asyncio.to_thread(sweep, True)
    sender = asyncio.create_task(mail.worker()) if mail.configured() else None
    task = asyncio.create_task(clock_task()) if not PRODUCTION and os.getenv("DISABLE_CLOCK") != "1" else None
    yield
    for job in (sender, task):
        if job:
            job.cancel()
            with suppress(asyncio.CancelledError):
                await job

app = FastAPI(title="CivicTrace", version="1.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
app.include_router(accounts.router)
app.include_router(proof.router)
app.include_router(reports.router)
origins = [part.strip() for part in os.getenv("ALLOWED_ORIGINS", "").split(",") if part.strip()]
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST", "PATCH", "PUT"],
                       allow_headers=["Authorization", "Content-Type"])

class PayloadLimit:
    def __init__(self, app):
        self.app = app
        self.upload_slot = asyncio.Semaphore(1) if PRODUCTION else None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in ("POST", "PATCH", "PUT"):
            await self.app(scope, receive, send)
            return
        if self.upload_slot is not None:
            async with self.upload_slot:
                await self.handle(scope, receive, send)
        else:
            await self.handle(scope, receive, send)

    async def handle(self, scope, receive, send):
        limit = 17 * 1024 * 1024
        chunks = []
        total = 0
        while True:
            message = await receive()
            if message["type"] != "http.request":
                return
            total += len(message.get("body", b""))
            if total > limit:
                await JSONResponse({"detail": "Request exceeds 17 MiB."}, status_code=413)(scope, receive, send)
                return
            chunks.append(message)
            if not message.get("more_body"):
                break
        iterator = iter(chunks)
        async def bounded_receive():
            return next(iterator, {"type": "http.disconnect"})
        await self.app(scope, bounded_receive, send)

app.add_middleware(PayloadLimit)

@app.exception_handler(OperationalError)
@app.exception_handler(InterfaceError)
@app.exception_handler(PoolTimeout)
async def database_unavailable(_, exc):
    logging.getLogger(__name__).warning("Database temporarily unavailable (%s)", type(exc).__name__)
    return JSONResponse({"detail": "Database temporarily unavailable. Please retry shortly."},
                        status_code=503, headers={"Retry-After": "5"})

@app.get("/api/ready")
def readiness():
    # Startup includes migrations and a database sweep. Repeated platform health
    # probes must not prevent the external database from sleeping.
    return {"status": "ok"}

@app.exception_handler(RequestValidationError)
@app.exception_handler(ValidationError)
async def invalid(_, exc):
    fields = [str(error["loc"][-1]) for error in exc.errors() if error["loc"]]
    return JSONResponse({"detail": "Check the submitted fields" + (": " + ", ".join(fields) if fields else ".")}, status_code=422)

@app.exception_handler(IntegrityError)
async def conflict(_, exc):
    return JSONResponse({"detail": "The request conflicts with an existing record."}, status_code=409)

@app.get("/api/health")
def health(session=Depends(database)):
    session.execute(text("SELECT 1"))
    return {"status": "ok", "demo": DEMO}

@app.get("/api/config")
def config():
    return turnstile.public_settings()


@app.post("/api/register", status_code=201)
def create_account(data: Registration, request: Request, session=Depends(database)):
    limited(session, request, "register", 10, 900)
    turnstile.verify(session, data.turnstile_token, "register")
    return register(session, data)

@app.post("/api/login")
def sign_in(data: Credentials, request: Request, session=Depends(database)):
    limited(session, request, "login", 30, 900)
    turnstile.verify(session, data.turnstile_token, "login")
    return login(session, data)

@app.get("/api/me")
def me(user=Depends(current_user)):
    return profile(user)

@app.get("/api/catalog")
def catalog(session=Depends(database)):
    return {"departments": [serialize(row) for row in session.scalars(select(Department).order_by(Department.id))],
            "categories": [serialize(row) for row in session.scalars(select(Category).order_by(Category.id))]}

@app.get("/api/public")
def transparency(category_id: int | None = None, department_id: int | None = None,
                 ward: str | None = None, after: int | None = None, before: int | None = None, session=Depends(database)):
    evaluate_deadlines(session)
    # Filter ward groups through the same minimum sample threshold used by the unrestricted view.
    return public_summary(session, {"category_id": category_id, "department_id": department_id,
                                    "ward": ward, "after": after, "before": before})

@app.post("/api/suggest")
def suggest(data: Suggestion, user=Depends(current_user), session=Depends(database)):
    require(user, "citizen")
    result = predict(data.text)
    suggested = session.scalar(select(Category).where(Category.name == result["category"]))
    category = session.get(Category, data.category_id) if data.category_id else suggested
    department = session.get(Department, category.department_id) if category else None
    return {**result, "category_id": suggested.id if suggested else None,
            "department": department.name if department else None, "deadline": now() + department.sla_hours * 3600 if department else None,
            "matches": duplicates(session, data)}

def complaint_views(session, rows):
    # Avoid three remote database lookups per case on a hosted dashboard.
    if not rows:
        return []
    departments = dict(session.execute(select(Department.id, Department.name)).all())
    categories = dict(session.execute(select(Category.id, Category.name)).all())
    officers = dict(session.execute(select(User.id, User.name).where(
        User.id.in_({r.officer_id for r in rows if r.officer_id}))).all())
    timestamp = now()
    return [{**serialize(row, ("citizen_id", "demo_offset", "seed_key")), "reference": complaint_code(row),
             "department": departments[row.department_id], "category": categories[row.category_id],
             "officer": officers.get(row.officer_id), "server_time": timestamp + row.demo_offset,
             "overdue": row.state not in CLOSED and timestamp + row.demo_offset >= row.deadline}
            for row in rows]


def complaint_view(session, row):
    return complaint_views(session, [row])[0]


@app.post("/api/validate-photo")
def validate_photo(request: Request, payload: str = Form(...), photo: UploadFile = File(...),
                   previous: list[UploadFile] = File(default=[]), dispute: bool = Form(False), resolution_id: int | None = Form(None),
                   session=Depends(database), user=Depends(current_user)):
    if resolution_id is not None:
        require(user, "officer")
        resolution=lookup(session,user,resolution_id)
        if resolution.officer_id!=user.id or resolution.state not in proof.ACTIVE:
            raise HTTPException(403,"Assigned officer required.")
    else:
        resolution=None
        require(user, "citizen")
    limited(session, request, f"photo-{user.id}", 100, 900)
    data = Suggestion.model_validate_json(payload)
    category = session.get(Category, data.category_id) if data.category_id else None
    if not category:
        raise HTTPException(422, "Choose a valid category.")
    if len(previous) > 3:
        raise HTTPException(422, "TOO_MANY_IMAGES")
    context = data.text
    if resolution:
        category = session.get(Category,resolution.category_id)
        context = resolution.title+" "+resolution.description
    current = screen(session, user, category.name, context, [photo], before=not dispute,
                     resolution=resolution,review=True)[0]
    if previous:
        from .workflow import file_data
        from .vision import similar
        for other in previous:
            prior = file_data(other)
            if prior[2] == current[2] or similar(prior[3], current[3]):
                raise HTTPException(422, "REJECTED_REUSE")
    if current[5]["flags"]:
        if request.headers.get("X-ProofGate")=="2":
            return {"status":"REQUIRES_REVIEW","flags":current[5]["flags"]}
        raise HTTPException(422,"REQUIRES_REVIEW")
    return {"status": "ACCEPTED"}


@app.post("/api/complaints", status_code=201)
def create_complaint(request: Request, payload: str = Form(...), photos: list[UploadFile] = File(default=[]),
                     session=Depends(database), user=Depends(current_user)):
    require(user, "citizen")
    limited(session, request, f"submit-{user.id}", 20, 3600)
    data = Submission.model_validate_json(payload)
    turnstile.verify(session, data.turnstile_token, "complaint")
    row = proof.intake(session,user,data,photos)
    session.commit()
    if not row:
        return JSONResponse({"review": True},status_code=202)
    return complaint_view(session, row)

@app.get("/api/complaints")
def complaints(q: str = "", state: str = "", category_id: int | None = None, ward: str = "", priority: str = "",
               after: int | None = None, before: int | None = None, queue: str = "", sort: str = "recent",
               page: int = 1, session=Depends(database), user=Depends(current_user)):
    evaluate_deadlines(session)
    query = select(Complaint).where(scope(user))
    if q:
        if q.upper().startswith("CT-") and q.rsplit("-", 1)[-1].isdigit():
            query = query.where(Complaint.id == int(q.rsplit("-", 1)[-1]))
        else:
            query = query.where(or_(Complaint.title.icontains(q, autoescape=True), Complaint.description.icontains(q, autoescape=True)))
    for column, value in ((Complaint.state, state), (Complaint.category_id, category_id),
                          (Complaint.ward, ward), (Complaint.priority, priority)):
        if value:
            query = query.where(column == value)
    if after:
        query = query.where(Complaint.created_at >= after)
    if before:
        query = query.where(Complaint.created_at < before)
    if queue == "escalated":
        query = query.where(Complaint.escalated_at.is_not(None), Complaint.state.not_in(CLOSED))
    if queue == "overdue":
        query = query.where(Complaint.deadline <= now() + Complaint.demo_offset, Complaint.state.not_in(CLOSED))
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    ordering = Complaint.deadline.asc() if sort == "deadline" else Complaint.created_at.desc()
    page = max(1, min(page, 10000))
    rows = session.scalars(query.order_by(ordering, Complaint.id.desc()).offset((page - 1) * 12).limit(12)).all()
    return {"items": complaint_views(session, rows), "total": total, "page": page, "page_size": 12}

@app.get("/api/dashboard")
def dashboard(session=Depends(database), user=Depends(current_user)):
    evaluate_deadlines(session)
    rows = session.scalars(select(Complaint).where(scope(user)).order_by(Complaint.created_at.desc(), Complaint.id.desc())).all()
    views = complaint_views(session, rows)
    states = {name: sum(row.state == name for row in rows) for name in sorted({row.state for row in rows})}
    closed = [row for row in rows if row.closed_at and row.state!="Withdrawn"]
    active = [row for row in views if row["state"] not in CLOSED]
    own = user.role == "citizen"
    ratings = dict(session.execute(select(Feedback.complaint_id, Feedback.rating).where(
        Feedback.citizen_id == user.id)).all()) if own else {}
    verified = [r for r in views if own and r["state"] == "Citizen Verified"]
    mine = [r for r in active if user.role != "officer" or r["officer_id"] == user.id]
    def order(r):
        return (r["state"] != "Disputed", not r["overdue"], r["priority"] != "Urgent", r["deadline"])
    activity = session.execute(select(Audit.timestamp, Audit.complaint_id, Audit.state, Audit.action)
                               .join(Complaint, Complaint.id == Audit.complaint_id).where(scope(user), Audit.action != "note" if own else True)
                               .order_by(Audit.timestamp.desc(), Audit.id.desc()).limit(6)).mappings().all()
    return {"activity": activity, "satisfaction": None if own else satisfaction(session, rows, dict(session.execute(
                select(Department.id, Department.name)).all())),
            "workload": len(mine), "priority_cases": sorted(mine, key=order)[:4],
            "awaiting_feedback": [r for r in verified if r["id"] not in ratings],
            "reviewed": [dict(r, rating=ratings[r["id"]]) for r in verified if r["id"] in ratings],
            "total": len(views), "states": states, "overdue": sum(row["overdue"] for row in views),
            "escalated": sum(row["escalated_at"] is not None for row in active),
            "recent": views[:5], "upcoming": sorted((row for row in active if not row["overdue"]), key=lambda row: row["deadline"])[:5],
            "pending": [row for row in views if row["state"] == "Awaiting Citizen Verification"][:5],
            "average_resolution_hours": round(sum(row.closed_at - row.created_at for row in closed) / (3600 * len(closed)), 2) if closed else None,
            "verified_rate": states.get("Citizen Verified", 0) / len(closed) if closed else None,
            "alerts": civic_lens(session, rows) if user.role in ("supervisor", "admin") else []}

@app.get("/api/supervisor/review")
def review_overview(session=Depends(database), user=Depends(current_user)):
    require(user, "supervisor")
    evaluate_deadlines(session)
    rows = session.scalars(select(Complaint).order_by(Complaint.created_at.desc(), Complaint.id.desc())).all()
    evidence_rows = session.scalars(select(Evidence).options(defer(Evidence.content)).where(Evidence.kind == "after"))
    flagged = {item.complaint_id for item in evidence_rows if item.checks["warnings"]}
    open_rows = [row for row in rows if row.state not in CLOSED]
    officers = session.scalars(select(User).where(User.role == "officer").order_by(User.name))
    workload = [{"name": officer.name, "department": session.get(Department, officer.department_id).name,
                 "active": sum(row.officer_id == officer.id for row in open_rows)}
                for officer in officers if officer.department_id is not None]
    decisions = session.scalars(select(Audit).where(Audit.actor_role == "supervisor",
                                                    Audit.action.in_(("reopen", "close", "reassign", "deadline")))
                                .order_by(Audit.id.desc()).limit(30))
    return {"flagged": complaint_views(session, [row for row in open_rows if row.id in flagged][:30]),
            "workload": workload, "decisions": [serialize(item) for item in decisions],
            "reopened": complaint_views(session, [row for row in rows if row.state == "Reopened"][:30])}

@app.get("/api/complaints/{complaint_id}")
def complaint_detail(complaint_id: int, session=Depends(database), user=Depends(current_user)):
    evaluate_deadlines(session)
    row = lookup(session, user, complaint_id)
    review = own_review(session, row.id) if user.role == "citizen" else None
    attempt = session.scalar(select(Resolution).where(Resolution.complaint_id == row.id)
                             .order_by(Resolution.id.desc()))
    verification_end = (verification_start(session, attempt) + session.get(Department, row.department_id).verification_hours * 3600
                        if attempt and row.state == "Awaiting Citizen Verification" else None)
    return {**complaint_view(session, row), "verification_end": verification_end, "feedback": serialize(review) if review and review.citizen_id == user.id else None,
            "timeline": [serialize(event) for event in session.scalars(select(Audit).where(Audit.complaint_id == row.id, Audit.action != "note" if user.role == "citizen" else True).order_by(Audit.id))],
            "resolutions": [serialize(item) for item in session.scalars(select(Resolution).where(Resolution.complaint_id == row.id).order_by(Resolution.id))],
            "evidence": [serialize(item, ("content", "storage_key", "sha256", "phash")) for item in session.scalars(
                select(Evidence).options(defer(Evidence.content)).where(Evidence.complaint_id == row.id).order_by(Evidence.id))],
            "eligible_officers": [dict(id=item.id, name=item.name) for item in session.scalars(select(User).where(
                User.role == "officer", User.department_id == row.department_id))] if user.role == "supervisor" else []}

@app.post("/api/complaints/{complaint_id}/feedback", status_code=201)
@app.patch("/api/complaints/{complaint_id}/feedback")
def feedback(complaint_id: int, data: Review, request: Request, session=Depends(database), user=Depends(current_user)):
    return save_review(session, user, complaint_id, data, request.method == "PATCH")


@app.post("/api/complaints/{complaint_id}/actions")
def complaint_action(complaint_id: int, request: Request, payload: str = Form(...), photos: list[UploadFile] = File(default=[]),
                     session=Depends(database), user=Depends(current_user)):
    if photos:
        limited(session,request,f"evidence-{user.id}",40,3600)
    lookup(session, user, complaint_id)
    evaluate_deadlines(session)
    row = lookup(session, user, complaint_id, lock=True)
    transition(session, user, row, Action.model_validate_json(payload), photos)
    session.commit()
    return complaint_view(session, row)

@app.post("/api/complaints/{complaint_id}/support")
def support(complaint_id: int, data: Suggestion, session=Depends(database), user=Depends(current_user)):
    require(user, "citizen")
    if not any(item["id"] == complaint_id for item in duplicates(session, data)):
        raise HTTPException(404, "No matching complaint was found.")
    existing = session.scalar(select(Support).where(Support.complaint_id == complaint_id, Support.citizen_id == user.id))
    if not existing:
        session.add(Support(complaint_id=complaint_id, citizen_id=user.id))
        session.commit()
    return {"supported": True}

@app.get("/api/evidence/{evidence_id}")
def image(evidence_id: int, session=Depends(database), user=Depends(current_user)):
    item = session.get(Evidence, evidence_id, options=[defer(Evidence.content)])
    if not item:
        raise HTTPException(404, "Evidence not found.")
    lookup(session, user, item.complaint_id)
    headers = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
    if item.content is not None:
        return Response(item.content, media_type=item.media_type, headers=headers)
    return FileResponse(ROOT / "evidence" / item.storage_key, media_type=item.media_type, headers=headers)

@app.get("/api/notifications")
def notifications(page: int = 1, size: int = 20, category: str = "all",
                  session=Depends(database), user=Depends(current_user)):
    page, size = max(1, min(page, 100000)), max(1, min(size, 50))
    own = Notification.user_id == user.id
    filtered = select(Notification).where(own)
    if category == "unread":
        filtered = filtered.where(~Notification.read)
    elif category != "all":
        filtered = filtered.where(Notification.category == category)
    items = session.scalars(filtered.order_by(Notification.id.desc()).offset((page-1)*size).limit(size+1)).all()
    unread = session.scalar(select(func.count(Notification.id)).where(own, ~Notification.read))
    ids = {item.complaint_id for item in items[:size] if item.complaint_id}
    refs = {c.id: complaint_code(c) for c in session.execute(select(Complaint.id, Complaint.created_at)
            .where(Complaint.id.in_(ids), scope(user)))} if ids else {}
    result = [{**serialize(item), "reference": refs.get(item.complaint_id),
               "complaint_id": item.complaint_id if item.complaint_id in refs else None} for item in items[:size]]
    return {"unread": unread, "more": len(items) > size, "items": result}

@app.patch("/api/notifications")
def read_notifications(notification_id: int | None = None, session=Depends(database), user=Depends(current_user)):
    statement = update(Notification).where(Notification.user_id == user.id)
    if notification_id is not None:
        statement = statement.where(Notification.id == notification_id)
    count = session.execute(statement.values(read=True)).rowcount
    session.commit()
    return {"updated": count}

@app.get("/api/admin")
def admin_overview(session=Depends(database), user=Depends(current_user)):
    require(user, "admin")
    return {"history": [serialize(x) for x in session.scalars(select(AdminHistory).order_by(AdminHistory.id.desc()).limit(50))],
            "users": [profile(row) for row in session.scalars(select(User).order_by(User.id).limit(250))],
            "audit": [serialize(item) for item in session.scalars(select(Audit).order_by(Audit.timestamp.desc(), Audit.id.desc()).limit(100))],
            "demo": DEMO}

@app.put("/api/admin/departments/{item_id}")
def save_department(item_id: int, data: DepartmentInput, session=Depends(database), user=Depends(current_user)):
    require(user, "admin")
    item = session.get(Department, item_id) if item_id else Department()
    if not item:
        raise HTTPException(404, "Department not found.")
    for key, value in data.model_dump().items():
        setattr(item, key, value)
    session.add(item)
    session.flush()
    session.add(AdminHistory(actor_id=user.id, action="Department policy saved", target_id=item.id))
    session.commit()
    return serialize(item)

@app.put("/api/admin/categories/{item_id}")
def save_category(item_id: int, data: CategoryInput, session=Depends(database), user=Depends(current_user)):
    require(user, "admin")
    item = session.get(Category, item_id) if item_id else Category()
    if not item or not session.get(Department, data.department_id):
        raise HTTPException(404, "Category or department not found.")
    if DEMO and item_id:
        from .catalog import CATALOG
        if item.name in {name for name, _, _ in CATALOG} and (item.name != data.name or item.department_id != data.department_id):
            raise HTTPException(422, "The guided demo requires the seeded categories and their routing.")
    item.name, item.department_id = data.name, data.department_id
    session.add(item)
    session.flush()
    session.add(AdminHistory(actor_id=user.id, action="Category saved", target_id=item.id))
    session.commit()
    return serialize(item)

@app.patch("/api/admin/users/{item_id}")
def change_role(item_id: int, data: RoleInput, session=Depends(database), user=Depends(current_user)):
    require(user, "admin")
    target = session.get(User, item_id)
    if not target or target.id == user.id:
        raise HTTPException(422, "Select another existing account.")
    if DEMO and target.email.endswith("@civictrace.test"):
        raise HTTPException(422, "The guided demo requires the seeded accounts to keep their roles.")
    if data.role == "officer" and (not data.department_id or not session.get(Department, data.department_id)):
        raise HTTPException(422, "Select a valid officer department.")
    new_department = data.department_id if data.role == "officer" else None
    if target.role != data.role or target.department_id != new_department:
        assigned = session.scalars(select(Complaint).where(Complaint.officer_id == target.id,
                                                            Complaint.state.not_in(CLOSED)).with_for_update()).all()
        for complaint in assigned:
            complaint.officer_id = None
            event = audit(session, complaint, "officer_role_changed", user, "Officer permissions changed",
                  details={"previous_officer_id": target.id, "department_id": complaint.department_id})
            from .workflow import notify
            notify(session, complaint, event)
    target.role, target.department_id = data.role, new_department
    session.add(AdminHistory(actor_id=user.id, action="Role or department changed", target_id=target.id))
    session.commit()
    return profile(target)

@app.post("/api/demo/breach/{item_id}")
def simulate(item_id: int, session=Depends(database), user=Depends(current_user)):
    require(user, "admin")
    if not DEMO:
        raise HTTPException(404, "Demo mode disabled.")
    row = lookup(session, user, item_id, lock=True)
    if not row.synthetic or row.state in CLOSED:
        raise HTTPException(422, "Choose an open synthetic complaint.")
    if not row.escalated_at and now() + row.demo_offset < row.deadline:
        row.demo_offset = max(0, row.deadline - now() + 5)
        audit(session, row, "demo_time_advanced", user, "Synthetic deadline simulation", details={"offset": row.demo_offset})
    session.commit()
    return {"escalated": evaluate_deadlines(session)}

@app.post("/api/demo/reset")
def demo_reset(session=Depends(database), user=Depends(current_user)):
    require(user, "admin")
    if not DEMO:
        raise HTTPException(404, "Demo mode disabled.")
    raise HTTPException(409, "Use the audited, ID-based offline demo maintenance command.")

@app.get("/api/demo/illustrations/{variant}")
def demo_illustration(variant: str):
    if not DEMO or variant not in ("before", "after"):
        raise HTTPException(404, "Illustration unavailable.")
    from .seed import illustrative_image
    return Response(illustrative_image(repaired=variant == "after"), media_type="image/png",
                    headers={"Content-Disposition": f'attachment; filename="civictrace-demo-{variant}.png"'})

DIST = ROOT / "frontend" / "dist"

@app.get("/assets/{asset}", include_in_schema=False)
def frontend_asset(asset: str):
    directory = (DIST / "assets").resolve()
    path = (directory / asset).resolve()
    if path.parent != directory or not path.is_file():
        raise HTTPException(404, "Frontend asset not found.")
    return FileResponse(path, headers={"Cache-Control": "public, max-age=31536000, immutable"})

@app.get("/{client_path:path}", include_in_schema=False)
def client(client_path: str):
    if client_path == "api" or client_path.startswith("api/"):
        raise HTTPException(404, "API route not found.")
    if client_path in {"logo.svg"} and (DIST / client_path).is_file():
        return FileResponse(DIST / client_path)
    if (DIST / "index.html").is_file():
        return FileResponse(DIST / "index.html", headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"})
    raise HTTPException(404, "Start the Vite frontend or build the production bundle.")
