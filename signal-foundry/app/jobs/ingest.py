from app.config import get_settings
from app.database import SessionLocal
from app.services.procurement.ingestion import ingest


def main() -> int:
    with SessionLocal() as db:
        run = ingest(db, get_settings())
        print(
            f"Ingestion {run.status}: seen={run.records_seen}, inserted={run.records_inserted}, updated={run.records_updated}; {run.error_message or ''}"
        )
        return 0 if run.status == "SUCCESS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
