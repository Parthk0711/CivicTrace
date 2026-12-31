from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, Index, JSON, Boolean, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column as col

from .db import Base

def now():
    return int(datetime.now(timezone.utc).timestamp())

class Department(Base):
    __tablename__ = "departments"
    id: Mapped[int] = col(primary_key=True)
    name: Mapped[str] = col(String(100), unique=True)
    sla_hours: Mapped[int] = col(default=72)
    escalation_role: Mapped[str] = col(String(20), default="supervisor")
    verification_hours: Mapped[int] = col(default=72)

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = col(primary_key=True)
    email: Mapped[str] = col(String(254), unique=True)
    name: Mapped[str] = col(String(100))
    password: Mapped[str] = col(String(255))
    session_version: Mapped[int] = col(default=0, server_default="0")
    verified_at: Mapped[int | None]
    email_preferences: Mapped[dict | None] = col(JSON)
    role: Mapped[str] = col(String(20), default="citizen")
    department_id: Mapped[int | None] = col(ForeignKey("departments.id"))

class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = col(primary_key=True)
    name: Mapped[str] = col(String(100), unique=True)
    department_id: Mapped[int] = col(ForeignKey("departments.id"))

class Complaint(Base):
    __tablename__ = "complaints"
    id: Mapped[int] = col(primary_key=True)
    citizen_id: Mapped[int] = col(ForeignKey("users.id"), index=True)
    category_id: Mapped[int] = col(ForeignKey("categories.id"), index=True)
    department_id: Mapped[int] = col(ForeignKey("departments.id"), index=True)
    officer_id: Mapped[int | None] = col(ForeignKey("users.id"))
    title: Mapped[str] = col(String(160))
    description: Mapped[str] = col(Text)
    address: Mapped[str] = col(String(300))
    ward: Mapped[str] = col(String(100), index=True)
    latitude: Mapped[float | None] = col(Float)
    longitude: Mapped[float | None] = col(Float)
    priority: Mapped[str] = col(String(20))
    state: Mapped[str] = col(String(40), index=True)
    created_at: Mapped[int] = col(default=now)
    deadline: Mapped[int] = col(index=True)
    original_deadline: Mapped[int]
    escalated_at: Mapped[int | None]
    closed_at: Mapped[int | None]
    demo_offset: Mapped[int] = col(default=0)
    seed_key: Mapped[str | None] = col(String(48))
    __table_args__ = (Index("uq_complaint_seed", "seed_key", unique=True),)
    synthetic: Mapped[bool] = col(Boolean, default=False)
    prediction: Mapped[dict] = col(JSON, default=dict)

class Audit(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = col(primary_key=True)
    complaint_id: Mapped[int] = col(ForeignKey("complaints.id"), index=True)
    actor_id: Mapped[int | None] = col(ForeignKey("users.id"))
    actor_role: Mapped[str] = col(String(20))
    action: Mapped[str] = col(String(40))
    previous: Mapped[str] = col(String(40))
    state: Mapped[str] = col(String(40))
    reason: Mapped[str] = col(Text)
    timestamp: Mapped[int] = col(default=now)
    details: Mapped[dict] = col(JSON, default=dict)

class Resolution(Base):
    __tablename__ = "resolutions"
    id: Mapped[int] = col(primary_key=True)
    complaint_id: Mapped[int] = col(ForeignKey("complaints.id"), index=True)
    officer_id: Mapped[int] = col(ForeignKey("users.id"))
    action: Mapped[str] = col(String(200))
    remarks: Mapped[str] = col(Text)
    submitted_at: Mapped[int] = col(default=now)
    decision: Mapped[str | None] = col(String(20))
    decision_at: Mapped[int | None]
    reason: Mapped[str | None] = col(Text)

class Evidence(Base):
    __tablename__ = "evidence_records"
    id: Mapped[int] = col(primary_key=True)
    complaint_id: Mapped[int] = col(ForeignKey("complaints.id"), index=True)
    resolution_id: Mapped[int | None] = col(ForeignKey("resolutions.id"))
    kind: Mapped[str] = col(String(20))
    sha256: Mapped[str] = col(String(64), index=True)
    phash: Mapped[str] = col(String(16))
    uploaded_at: Mapped[int | None] = col(default=now)
    media_type: Mapped[str] = col(String(30))
    storage_key: Mapped[str] = col(String(40), unique=True)
    content: Mapped[bytes | None] = col(LargeBinary)
    checks: Mapped[dict] = col(JSON)

class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("user_id", "event_key"),)
    id: Mapped[int] = col(primary_key=True)
    user_id: Mapped[int] = col(ForeignKey("users.id"), index=True)
    complaint_id: Mapped[int | None] = col(ForeignKey("complaints.id"))
    category: Mapped[str] = col(String(24), default="updates", server_default="updates")
    tone: Mapped[str] = col(String(12), default="info", server_default="info")
    event_key: Mapped[str] = col(String(100))
    message: Mapped[str] = col(String(300))
    created_at: Mapped[int] = col(default=now)
    read: Mapped[bool] = col(default=False)

class Support(Base):
    __tablename__ = "complaint_support"
    __table_args__ = (UniqueConstraint("complaint_id", "citizen_id"),)
    id: Mapped[int] = col(primary_key=True)
    complaint_id: Mapped[int] = col(ForeignKey("complaints.id"))
    citizen_id: Mapped[int] = col(ForeignKey("users.id"))

class RateLimit(Base):
    __tablename__ = "rate_limits"
    key: Mapped[str] = col(String(100), primary_key=True)
    count: Mapped[int] = col(Integer, default=0)
    expires: Mapped[int] = col(index=True)


class Feedback(Base):
    __tablename__ = "feedback"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),)
    id: Mapped[int] = col(primary_key=True)
    complaint_id: Mapped[int] = col(ForeignKey("complaints.id"), unique=True)
    resolution_id: Mapped[int] = col(ForeignKey("resolutions.id"), unique=True)
    citizen_id: Mapped[int] = col(ForeignKey("users.id"))
    department_id: Mapped[int] = col(ForeignKey("departments.id"))
    rating: Mapped[int]
    dimensions: Mapped[dict] = col(JSON)
    tags: Mapped[list] = col(JSON)
    comment: Mapped[str] = col(String(500))
    created_at: Mapped[int] = col(default=now)
    updated_at: Mapped[int] = col(default=now)


class AdminHistory(Base):
    __tablename__ = "admin_history"
    id: Mapped[int] = col(primary_key=True)
    actor_id: Mapped[int] = col(ForeignKey("users.id"))
    action: Mapped[str] = col(String(40))
    target_id: Mapped[int]
    timestamp: Mapped[int] = col(default=now)


class Challenge(Base):
    __tablename__ = "account_challenges"
    id: Mapped[str] = col(String(64), primary_key=True)
    kind: Mapped[str] = col(String(12))
    email: Mapped[str] = col(String(254), index=True)
    name: Mapped[str] = col(String(100))
    password_hash: Mapped[str | None] = col(String(255))
    digest: Mapped[str] = col(String(64), unique=True)
    issued: Mapped[int]
    expires: Mapped[int]
    attempts: Mapped[int] = col(default=0)
    used: Mapped[bool] = col(default=False)


class Outbox(Base):
    __tablename__ = "email_outbox"
    id: Mapped[str] = col(String(36), primary_key=True)
    event_key: Mapped[str] = col(String(180), unique=True)
    user_id: Mapped[int | None] = col(ForeignKey("users.id"))
    kind: Mapped[str] = col(String(40))
    context: Mapped[dict] = col(JSON)
    state: Mapped[str] = col(String(16))
    priority: Mapped[int]
    attempts: Mapped[int] = col(default=0)
    due: Mapped[int]
    created: Mapped[int] = col(default=now)
    result: Mapped[str | None] = col(String(100))
    __table_args__ = (Index("ix_mail_due", "state", "due"),)

class OriginalPhoto(Base):
    """Private source bytes. Only the metadata-stripped derivative is served."""
    __tablename__ = "original_photos"
    evidence_id: Mapped[int] = col(ForeignKey("evidence_records.id", ondelete="CASCADE"), primary_key=True)
    source: Mapped[bytes] = col(LargeBinary, deferred=True)

class ProofReview(Base):
    __tablename__ = "proof_reviews"
    id: Mapped[int] = col(primary_key=True)
    citizen_id: Mapped[int] = col(ForeignKey("users.id"))
    edit_id: Mapped[int | None] = col(ForeignKey("complaints.id"))
    payload: Mapped[dict] = col(JSON)
    flags: Mapped[list] = col(JSON)
    source: Mapped[bytes | None] = col(LargeBinary, deferred=True)
    preview: Mapped[bytes | None] = col(LargeBinary, deferred=True)
    created_at: Mapped[int] = col(default=now)
    decided_by: Mapped[int | None] = col(ForeignKey("users.id"))
    decision: Mapped[str | None] = col(String(20))
    note: Mapped[str | None] = col(String(500))
    decided_at: Mapped[int | None]
