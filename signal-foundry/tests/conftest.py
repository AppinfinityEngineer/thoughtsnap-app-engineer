import json
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import Base, make_engine, utcnow
from app.models import Customer, Prospect, Tender
from app.services.procurement.adapters import FindATenderAdapter
from app.services.seed import seed


@pytest.fixture
def settings():
    return Settings(
        _env_file=None,
        secret_key="s" * 48,
        admin_password="test-password-long-enough",
        send_enabled=False,
        customer_digest_send_enabled=False,
        outreach_delay_seconds=0,
    )


@pytest.fixture
def db(tmp_path, settings):
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        seed(session, settings)
        yield session
    engine.dispose()


@pytest.fixture
def fts_package():
    data = json.loads((Path(__file__).parent / "fixtures/fts.json").read_text())
    data["releases"][0]["date"] = (utcnow() - timedelta(days=1)).isoformat() + "Z"
    data["releases"][0]["tender"]["tenderPeriod"]["endDate"] = (
        utcnow() + timedelta(days=18)
    ).isoformat() + "Z"
    return data


@pytest.fixture
def cf_package():
    data = json.loads((Path(__file__).parent / "fixtures/cf.json").read_text())
    data["releases"][0]["tender"]["tenderPeriod"]["endDate"] = (
        utcnow() + timedelta(days=22)
    ).isoformat() + "Z"
    return data


@pytest.fixture
def tender(db, settings, fts_package):
    row = Tender(**FindATenderAdapter(settings).normalise(fts_package["releases"][0]))
    db.add(row)
    db.commit()
    return row


@pytest.fixture
def customer(db):
    return db.scalar(select(Customer))


@pytest.fixture
def prospect(db, tender, settings):
    from app.services.procurement.canonical import sync_opportunities

    opportunities = sync_opportunities(db)
    row = Prospect(
        company_name="Example Office Cleaning Ltd",
        email="info@example.com",
        company_number="12345678",
        company_type="ltd",
        corporate_status="active",
        verification_status="VERIFIED",
        email_type="GENERIC",
        source_url="https://example.com/about",
        verification_evidence="Independent fictional test evidence of active corporate status",
        manual_approved=True,
        coverage_regions=["Wales"],
        service_categories=["all"],
        matched_opportunity=opportunities[0],
        verified_at=utcnow(),
        verified_company_number="12345678",
    )
    db.add(row)
    db.commit()
    return row


class FixtureAdapter(FindATenderAdapter):
    def __init__(self, settings, releases):
        super().__init__(settings)
        self.fixture_releases = releases

    def releases(self):
        yield from self.fixture_releases
