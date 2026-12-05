from app.config import get_settings
from app.database import SessionLocal
from app.services.email.digest import daily_digests


def main() -> int:
    with SessionLocal() as db:
        run = daily_digests(db, get_settings())
        print(
            f"Digests {run.status}: customers={run.records_seen}, transmitted={run.emails_sent}; {run.error_message or ''}"
        )
        return 0 if run.status == "SUCCESS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
