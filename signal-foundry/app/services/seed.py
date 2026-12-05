from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Customer, Vertical


def seed(db: Session, settings: Settings) -> None:
    if not db.get(Vertical, "commercial_cleaning"):
        db.add(
            Vertical(
                key="commercial_cleaning",
                name="Commercial cleaning",
                cpv_codes=["90900000", "90910000", "90911000", "90911200", "90919000", "98341130"],
                positive_phrases=[
                    "commercial cleaning",
                    "cleaning services",
                    "building cleaning",
                    "office cleaning",
                    "school cleaning",
                    "window cleaning",
                    "janitorial",
                    "housekeeping",
                    "deep cleaning",
                    "periodic cleaning",
                    "carpet cleaning",
                    "washroom services",
                    "accommodation cleaning",
                    "facilities cleaning",
                ],
                excluded_keywords=["data cleansing", "clean room software"],
            )
        )
        db.flush()
    if not db.scalar(select(Customer).where(Customer.email == "demo@example.com")):
        db.add(
            Customer(
                company_name="Demo Cleaning Ltd",
                email="demo@example.com",
                vertical="commercial_cleaning",
                regions=["Wales", "South West", "UK-wide"],
                nuts_codes=["UKL", "UKK", "TLL", "TLK"],
                minimum_match_score=settings.match_threshold,
                digest_hour=6,
            )
        )
    db.commit()
