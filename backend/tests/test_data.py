from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session
from alembic.config import Config
from alembic import command
import pytest

from app import db, maintenance, seed
from app.models import Audit, Complaint, Feedback, User, Resolution, now
from app.workflow import submit


def test_timelines_and_reviews(client):
    with db.Session() as s:
        rows = s.scalars(select(Complaint).where(Complaint.seed_key.is_not(None))).all()
        assert len(rows) == len({row.seed_key for row in rows}) == 108
        for row in rows:
            events = s.scalars(select(Audit).where(Audit.complaint_id == row.id).order_by(Audit.id)).all()
            assert events[0].timestamp == row.created_at and row.created_at > now() - 90*86400
            assert events[1].details["deadline"] == row.original_deadline
            assert all(a.timestamp <= b.timestamp and a.state == b.previous for a,b in zip(events,events[1:]))
            assert events[-1].state == row.state and events[-1].timestamp <= now()
            assert sum(e.action=="escalated" for e in events) == int(row.escalated_at is not None)
            for attempt in s.scalars(select(Resolution).where(Resolution.complaint_id==row.id)):
                assert row.created_at <= attempt.submitted_at <= (attempt.decision_at or now())
            review = s.scalar(select(Feedback).where(Feedback.complaint_id==row.id))
            if review:
                assert row.closed_at <= review.created_at and row.state == "Citizen Verified"
                assert s.get(Resolution,review.resolution_id).decision == "accept"


def test_upgrade_and_allowlist(tmp_path, monkeypatch, client):
    engine = create_engine("sqlite:///" + (tmp_path/"old.db").as_posix())
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setenv("ISOLATED_DEMO", "1")
    config = Config(str(db.ROOT / "backend/alembic.ini"))
    command.upgrade(config, "0001")
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (name,email,password,role) VALUES ('Fixture','test@example.test','sentinel','citizen')"))
    command.upgrade(config, "head")
    command.upgrade(config, "head")
    with Session(engine, expire_on_commit=False) as s:
        s.execute(text("PRAGMA foreign_keys=ON"))
        owner = s.get(User,1)
        assert owner.password == "sentinel"
        seed.initialize_catalog(s)
        payload = {"title":"Private fixture","description":"An unclassified example","address":"Test location",
                   "ward":"Test locality","priority":"Routine","category_id":1}
        ids = [submit(s,owner,payload,{}).id for _ in range(2)]
        s.commit()
        seed.populate(s)
        assert len(maintenance.inventory(s))==2
        report = maintenance.plan(s, ids[:1])
        assert len(report["related_ids"]["audit_events"])==2 and len(report["add_scenarios"])==108
        assert len(maintenance.inventory(s))==2
        s.rollback()
        with pytest.raises(ValueError):
            maintenance.apply(s,ids,"unapproved")
        s.rollback()
        assert maintenance.apply(s,ids[:1],maintenance.confirmation(report))==108
        seed.populate(s)
        s.expire_all()
        assert len(maintenance.inventory(s))==109
        assert s.get(Complaint, ids[0]) is None and s.get(Complaint, ids[1]).title == payload["title"]
        assert s.get(User,1).password=="sentinel" and not s.execute(text("PRAGMA foreign_key_check")).all()
    engine.dispose()
