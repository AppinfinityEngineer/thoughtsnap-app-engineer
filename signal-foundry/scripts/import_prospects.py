import argparse
from pathlib import Path

import _bootstrap  # noqa: F401

from app.config import get_settings
from app.database import SessionLocal
from app.services.outreach.service import import_csv

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Import researched corporate prospects; never sends or approves email"
    )
    parser.add_argument("csv_file", type=Path)
    args = parser.parse_args()
    with SessionLocal() as db:
        added, skipped = import_csv(
            db, args.csv_file.read_text(encoding="utf-8-sig"), get_settings()
        )
        print(f"Imported {added}; skipped {skipped} existing emails. Review required.")
