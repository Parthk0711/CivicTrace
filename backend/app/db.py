import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
PRODUCTION = os.getenv("APP_ENV") == "production"
DEMO = os.getenv("DEMO_MODE", "0") == "1"
SECRET = os.getenv("SECRET_KEY", "local-dev-only-change-this-secret")
DATABASE = os.getenv("DATABASE_URL", f"sqlite:///{ROOT / 'civictrace.db'}")

def database_url(value, production=False):
    try:
        url = make_url(value)
    except ArgumentError:
        raise RuntimeError("DATABASE_URL is not a valid SQLAlchemy connection URL.") from None
    if url.drivername in ("postgres", "postgresql"):
        url = url.set(drivername="postgresql+psycopg")
    if url.get_backend_name() == "postgresql":
        query = url.query
        neon = (url.host or "").endswith(".neon.tech")
        if production or neon:
            sslmode = query.get("sslmode", "require")
            if sslmode not in ("require", "verify-ca", "verify-full"):
                raise RuntimeError("Hosted PostgreSQL connections require TLS.")
            url = url.update_query_dict({"sslmode": sslmode})
        if url.drivername != "postgresql+psycopg":
            raise RuntimeError("Use the psycopg PostgreSQL driver.")
    elif production or url.get_backend_name() != "sqlite":
        raise RuntimeError("Hosted CivicTrace requires PostgreSQL; local development also supports SQLite.")
    return url

URL = database_url(DATABASE, PRODUCTION)
SQLITE = URL.get_backend_name() == "sqlite"
if PRODUCTION and (SQLITE or SECRET == "local-dev-only-change-this-secret" or len(SECRET) < 32):
    raise RuntimeError("Production requires PostgreSQL and a secret of at least 32 characters.")
if PRODUCTION and DEMO and os.getenv("ISOLATED_DEMO") != "1":
    raise RuntimeError("Demo mode requires an isolated database and service in production.")
if PRODUCTION and os.getenv("EVIDENCE_STORAGE", "database") != "database":
    raise RuntimeError("Hosted evidence must use PostgreSQL storage.")

engine_options = {"pool_pre_ping": True, "hide_parameters": PRODUCTION}
if not SQLITE:
    engine_options.update(pool_size=2, max_overflow=0, pool_timeout=20, pool_recycle=240,
                          connect_args={"connect_timeout": 10, "prepare_threshold": None})
engine = create_engine(URL, **engine_options)

if SQLITE:
    @event.listens_for(engine, "connect")
    def sqlite_setup(connection, record):
        connection.execute("PRAGMA foreign_keys=ON")

Session = sessionmaker(engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

def database():
    with Session() as session:
        yield session
