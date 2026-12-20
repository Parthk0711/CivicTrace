import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app import auth, main
from app.db import Session, database_url
from app.models import Audit, Complaint, Evidence, User, now
from app.seed import populate
from app.workflow import evaluate_deadlines


def test_neon_url_and_local_sqlite():
    url = database_url("postgres://role:p%40ss@demo.neon.tech/neondb?channel_binding=require", True)
    assert url.drivername == "postgresql+psycopg"
    assert url.password == "p@ss"
    assert url.query["sslmode"] == "require"
    assert url.query["channel_binding"] == "require"
    assert database_url("sqlite:///local.db").get_backend_name() == "sqlite"
    with pytest.raises(RuntimeError):
        database_url("postgresql://role@demo.neon.tech/neondb?sslmode=disable", True)
    with pytest.raises(RuntimeError):
        database_url("sqlite:///local.db", True)


def test_bootstrap_retries_connection_failure(monkeypatch):
    from app import bootstrap

    attempts = []
    delays = []
    seeds = []

    def upgrade(config, revision):
        attempts.append(revision)
        if len(attempts) == 1:
            raise OperationalError(None, None, Exception("test connection unavailable"))

    monkeypatch.setattr(bootstrap.command, "upgrade", upgrade)
    monkeypatch.setattr(bootstrap.time, "sleep", delays.append)
    monkeypatch.setattr(bootstrap, "populate", seeds.append)
    monkeypatch.setattr(bootstrap.engine, "dispose", lambda: None)
    bootstrap.initialize()
    assert attempts == ["head", "head"]
    assert delays == [2]
    assert len(seeds) == 1


def test_reseed_and_deadline_catchup(client):
    with Session() as session:
        counts = [session.scalar(select(func.count(model.id))) for model in (Complaint, Evidence, User, Audit)]
        populate(session)
        assert counts == [session.scalar(select(func.count(model.id))) for model in (Complaint, Evidence, User, Audit)]
        row = session.scalar(select(Complaint).where(Complaint.escalated_at.is_(None),
                                                     Complaint.state == "Assigned"))
        assert row is not None
        row.deadline = now() - 1
        key = row.id
        session.commit()
    main.sweep()
    main.sweep()
    with Session() as session:
        assert session.get(Complaint, key).escalated_at is not None
        assert session.scalar(select(func.count(Audit.id)).where(
            Audit.complaint_id == key, Audit.action == "escalated")) == 1
    assert client.get("/api/ready").json() == {"status": "ok"}


def test_hosted_demo_passwords_and_privileges(client, monkeypatch):
    monkeypatch.setattr(auth, "PRODUCTION", True)
    for role in auth.ROLES:
        monkeypatch.setenv(f"DEMO_{role.upper()}_PASSWORD", f"synthetic-test-password-{role}")
    admin_email = "admin@civictrace.test"
    assert client.post("/api/login", json={"email": admin_email, "password": "CivicTrace2027!"}).status_code == 401
    login = client.post("/api/login", json={"email": "citizen@civictrace.test",
                                         "password": "synthetic-test-password-citizen"})
    assert login.status_code == 200
    citizen = {"Authorization": "Bearer " + login.json()["access_token"]}
    assert client.post("/api/demo/reset", headers=citizen).status_code == 403
    assert client.post("/api/demo/reset").status_code == 401
    assert client.post("/api/login", json={"email": admin_email,
                                           "password": "synthetic-test-password-citizen"}).status_code == 401
    assert client.post("/api/login", json={"email": admin_email,
                                           "password": "synthetic-test-password-admin"}).status_code == 200
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "synthetic-test-password-citizen")
    with pytest.raises(RuntimeError):
        auth.hosted_demo_passwords()
    # Restore only these fixture accounts for the remaining local workflow tests.
    with Session() as session:
        for address in ("citizen@civictrace.test", admin_email):
            account = session.scalar(select(User).where(User.email == address))
            account.password = auth.passwords.hash("CivicTrace2027!")
        session.commit()
