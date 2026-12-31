import os
import sys
import tempfile
from pathlib import Path

FOLDER = tempfile.TemporaryDirectory(prefix="civictrace-test-")
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(FOLDER.name) / "test.db").as_posix()
os.environ["EMAIL_ENABLED"] = "0"
os.environ["EMAIL_VERIFICATION_ENABLED"] = "0"
os.environ["DEMO_MODE"] = "1"
os.environ["DEMO_PASSWORD"] = "CivicTrace2027!"
os.environ["APP_ENV"] = "test"
os.environ["TURNSTILE_ENABLED"] = "0"
os.environ["DISABLE_CLOCK"] = "1"
os.environ["EVIDENCE_STORAGE"] = "database"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient

from app.db import Base, Session, engine
from app.main import app
from app.seed import populate

@pytest.fixture(scope="session")
def client():
    Base.metadata.create_all(engine)
    with Session() as session:
        populate(session)
    with TestClient(app) as test_client:
        yield test_client
    engine.dispose()

@pytest.fixture
def clean_case(client):
    """Each real-photo workflow needs a pristine evidence ledger for duplicate checks."""
    import sqlite3
    snapshot = sqlite3.connect(':memory:')
    with engine.connect() as connection:
        connection.connection.driver_connection.backup(snapshot)
    try:
        yield
    finally:
        with engine.connect() as connection:
            snapshot.backup(connection.connection.driver_connection)
        snapshot.close()



@pytest.fixture(autouse=True)
def isolate_limits(client):
    from app.models import RateLimit
    from sqlalchemy import delete
    with Session() as session:
        session.execute(delete(RateLimit))
        session.commit()
