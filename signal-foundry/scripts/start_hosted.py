"""Prepare the shared database, then replace this process with the web server."""

import os
import sys

import _bootstrap
from alembic.config import Config
from sqlalchemy import select

from alembic import command
from app.config import get_settings
from app.database import SessionLocal
from app.models import Opportunity
from app.services.matching.engine import run_matching
from app.services.seed import seed


def prepare_database() -> None:
    settings = get_settings()
    if not settings.database_url.startswith(
        ("postgresql://", "postgresql+psycopg://", "postgres://")
    ):
        raise RuntimeError("Hosted startup requires a durable PostgreSQL DATABASE_URL")
    os.chdir(_bootstrap.ROOT)
    command.upgrade(Config(str(_bootstrap.ROOT / "alembic.ini")), "head")
    with SessionLocal() as db:
        # Idempotent vertical and reserved demo customer; no prospects or messages.
        seed(db, settings)
        if db.scalar(select(Opportunity.id).limit(1)) is None:
            if run_matching(db, settings).status != "SUCCESS":
                raise RuntimeError("Initial canonical opportunity backfill failed; inspect Runs")


if __name__ == "__main__":
    prepare_database()
    os.execv(
        sys.executable,
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            os.environ.get("PORT", "8000"),
        ],
    )
