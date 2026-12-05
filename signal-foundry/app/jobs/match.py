from app.config import get_settings
from app.database import SessionLocal
from app.services.matching.engine import run_matching


def main() -> int:
    with SessionLocal() as db:
        run = run_matching(db, get_settings())
        print(f"Matching {run.status}: created={run.matches_created}; {run.error_message or ''}")
        return 0 if run.status == "SUCCESS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
