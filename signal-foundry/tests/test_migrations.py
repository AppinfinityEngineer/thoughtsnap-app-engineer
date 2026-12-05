import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import inspect

from app.database import make_engine


def test_hosted_startup_refuses_ephemeral_sqlite(tmp_path):
    root = Path(__file__).parent.parent
    database_file = tmp_path / "must-not-create.db"
    result = subprocess.run(
        [sys.executable, "scripts/start_hosted.py"],
        cwd=root,
        env={
            **os.environ,
            "APP_ENV": "production",
            "DATABASE_URL": f"sqlite:///{database_file}",
            "SECRET_KEY": "test-secret-" * 5,
            "ADMIN_PASSWORD": "test-password-long-enough",
            "PUBLIC_BASE_URL": "https://example.com",
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert "Hosted startup requires a durable PostgreSQL" in result.stderr
    assert not database_file.exists()


def test_fresh_alembic_database_and_no_model_drift(tmp_path):
    root = Path(__file__).parent.parent
    database = f"sqlite:///{tmp_path / 'migrated.db'}"
    environment = {**os.environ, "DATABASE_URL": database, "APP_ENV": "development"}
    for arguments in (["upgrade", "head"], ["check"]):
        result = subprocess.run(
            [sys.executable, "-m", "alembic", *arguments],
            cwd=root,
            env=environment,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
    engine = make_engine(database)
    assert {
        "tenders",
        "customers",
        "matches",
        "customer_deliveries",
        "prospects",
        "suppressions",
        "job_runs",
    }.issubset(inspect(engine).get_table_names())
    engine.dispose()
