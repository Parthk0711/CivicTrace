"""Initialize the database with bounded retries for a sleeping cloud database."""
import logging
import time

from alembic import command
from alembic.config import Config
from sqlalchemy.exc import InterfaceError, OperationalError

from .db import ROOT, Session, engine
from .seed import populate


def initialize():
    config = Config(str(ROOT / "backend" / "alembic.ini"))
    for attempt in range(5):
        try:
            command.upgrade(config, "head")
            with Session() as session:
                session.info["suppress_mail"] = True
                populate(session)
            return
        except (OperationalError, InterfaceError):
            engine.dispose()
            if attempt == 4:
                raise RuntimeError("Database initialization failed after five attempts.") from None
            delay = min(2 ** (attempt + 1), 10)
            logging.warning("Database unavailable during initialization; retrying in %s seconds.", delay)
            time.sleep(delay)


if __name__ == "__main__":
    initialize()
