import _bootstrap  # noqa: F401

from app.config import get_settings
from app.database import SessionLocal
from app.services.outreach.service import import_csv
from app.services.seed import seed

if __name__ == "__main__":
    with SessionLocal() as db:
        seed(db, get_settings())
        added, skipped = import_csv(
            db,
            (_bootstrap.ROOT / "data/sample_prospects.csv").read_text(encoding="utf-8"),
            get_settings(),
        )
        print(
            f"Cleaning vertical and demo customer ready. Example prospects: {added} added, {skipped} existing. No email sent."
        )
