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
from .models import Audit, Category, Complaint, Department, Evidence, Notification, RateLimit, Resolution, Support, User, now
from .schemas import Action, CategoryInput, DepartmentInput, RoleInput, Submission, Suggestion
from .workflow import (CLOSED, audit, complaint_code, duplicates, evaluate_deadlines, evidence, lookup,
                       scope, serialize, submit, transition)

def sweep():
    with Session() as session:
        evaluate_deadlines(session)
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
        await asyncio.to_thread(sweep)
    task = asyncio.create_task(clock_task()) if not PRODUCTION and os.getenv("DISABLE_CLOCK") != "1" else None
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

app = FastAPI(title="CivicTrace", version="1.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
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

@app.post("/api/register", status_code=201)
def create_account(data: Registration, request: Request, session=Depends(database)):
    limited(session, request, "register", 10, 900)
    return register(session, data)

@app.post("/api/login")
def sign_in(data: Credentials, request: Request, session=Depends(database)):
    limited(session, request, "login", 30, 900)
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

def complaint_view(session, row):
    officer = session.get(User, row.officer_id) if row.officer_id else None
    return {**serialize(row, ("citizen_id", "demo_offset")), "reference": complaint_code(row),
            "department": session.get(Department, row.department_id).name,
            "category": session.get(Category, row.category_id).name, "officer": officer.name if officer else None,
            "server_time": now() + row.demo_offset, "overdue": row.state not in CLOSED and now() + row.demo_offset >= row.deadline}

@app.post("/api/complaints", status_code=201)
def create_complaint(request: Request, payload: str = Form(...), photos: list[UploadFile] = File(default=[]),
                     session=Depends(database), user=Depends(current_user)):
    require(user, "citizen")
    limited(session, request, f"submit-{user.id}", 20, 3600)
    data = Submission.model_validate_json(payload)
    prediction = predict(f"{data.title} {data.description}")
    row = submit(session, user, data.model_dump(), prediction)
    evidence(session, row, photos, "before")
    session.commit()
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
    ordering = Complaint.deadline.asc() if sort == "deadline" else Complaint.id.desc()
    page = max(1, min(page, 10000))
    rows = session.scalars(query.order_by(ordering, Complaint.id.desc()).offset((page - 1) * 12).limit(12)).all()
    return {"items": [complaint_view(session, item) for item in rows], "total": total, "page": page, "page_size": 12}

@app.get("/api/dashboard")
def dashboard(session=Depends(database), user=Depends(current_user)):
    evaluate_deadlines(session)
    rows = session.scalars(select(Complaint).where(scope(user)).order_by(Complaint.id.desc())).all()
    views = [complaint_view(session, row) for row in rows]
    states = {name: sum(row.state == name for row in rows) for name in sorted({row.state for row in rows})}
    closed = [row for row in rows if row.closed_at]
    active = [row for row in views if row["state"] not in CLOSED]
    return {"total": len(views), "states": states, "overdue": sum(row["overdue"] for row in views),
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
    rows = session.scalars(select(Complaint).order_by(Complaint.id.desc())).all()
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
    return {"flagged": [complaint_view(session, row) for row in open_rows if row.id in flagged][:30],
            "workload": workload, "decisions": [serialize(item) for item in decisions],
            "reopened": [complaint_view(session, row) for row in rows if row.state == "Reopened"][:30]}

@app.get("/api/complaints/{complaint_id}")
def complaint_detail(complaint_id: int, session=Depends(database), user=Depends(current_user)):
    evaluate_deadlines(session)
    row = lookup(session, user, complaint_id)
    return {**complaint_view(session, row),
            "timeline": [serialize(event) for event in session.scalars(select(Audit).where(Audit.complaint_id == row.id).order_by(Audit.id))],
            "resolutions": [serialize(item) for item in session.scalars(select(Resolution).where(Resolution.complaint_id == row.id).order_by(Resolution.id))],
            "evidence": [serialize(item, ("content", "storage_key", "sha256", "phash")) for item in session.scalars(
                select(Evidence).options(defer(Evidence.content)).where(Evidence.complaint_id == row.id).order_by(Evidence.id))],
            "eligible_officers": [dict(id=item.id, name=item.name) for item in session.scalars(select(User).where(
                User.role == "officer", User.department_id == row.department_id))] if user.role == "supervisor" else []}

@app.post("/api/complaints/{complaint_id}/actions")
def complaint_action(complaint_id: int, payload: str = Form(...), photos: list[UploadFile] = File(default=[]),
                     session=Depends(database), user=Depends(current_user)):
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
def notifications(session=Depends(database), user=Depends(current_user)):
    items = session.scalars(select(Notification).where(Notification.user_id == user.id)
                            .order_by(Notification.id.desc()).limit(100)).all()
    unread = session.scalar(select(func.count(Notification.id)).where(Notification.user_id == user.id, Notification.read.is_(False)))
    return {"unread": unread, "items": [serialize(row) for row in items]}

@app.patch("/api/notifications")
def read_notifications(notification_id: int | None = None, session=Depends(database), user=Depends(current_user)):
    statement = update(Notification).where(Notification.user_id == user.id)
    if notification_id:
        statement = statement.where(Notification.id == notification_id)
    count = session.execute(statement.values(read=True)).rowcount
    session.commit()
    return {"updated": count}

@app.get("/api/admin")
def admin_overview(session=Depends(database), user=Depends(current_user)):
    require(user, "admin")
    return {"users": [profile(row) for row in session.scalars(select(User).order_by(User.id).limit(250))],
            "audit": [serialize(item) for item in session.scalars(select(Audit).order_by(Audit.id.desc()).limit(100))],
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
            audit(session, complaint, "officer_role_changed", user, "Officer permissions changed",
                  details={"previous_officer_id": target.id, "department_id": complaint.department_id})
    target.role, target.department_id = data.role, new_department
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
    from .seed import reset
    reset(session)
    return {"reset": True}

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
        return FileResponse(DIST / "index.html")
    raise HTTPException(404, "Start the Vite frontend or build the production bundle.")
