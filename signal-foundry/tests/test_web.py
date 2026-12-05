import re
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import get_db
from app.main import app
from app.models import Lead, OutreachMessage, Prospect, Suppression
from app.security import _attempts
from app.services.matching.engine import run_matching


def token(html: str) -> str:
    result = re.search(r'name="csrf"[^>]*value="([^"]+)"', html)
    assert result, html[:300]
    return result.group(1)


@pytest.fixture
def client(db, settings, monkeypatch):
    app.dependency_overrides[get_db] = lambda: db
    monkeypatch.setattr("app.routers.admin.get_settings", lambda: settings)
    monkeypatch.setattr("app.routers.public.get_settings", lambda: settings)
    _attempts.clear()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def login(client, settings):
    page = client.get("/admin/login")
    result = client.post(
        "/admin/login",
        data={
            "username": settings.admin_username,
            "password": settings.admin_password,
            "csrf": token(page.text),
        },
    )
    assert result.status_code == 200 and "Dashboard" in result.text
    return token(result.text)


def test_admin_protected_login_and_csrf(client, settings):
    assert client.get("/admin", follow_redirects=False).status_code == 303
    assert client.post("/admin/actions/match", data={}, follow_redirects=False).status_code == 303
    csrf = login(client, settings)
    assert client.post("/admin/actions/match", data={"csrf": "wrong"}).status_code == 403
    assert client.post("/admin/actions/match", data={"csrf": csrf}).status_code == 200


def test_all_admin_sections_render(client, settings, tender, customer, prospect, db):
    run_matching(db, settings)
    login(client, settings)
    for path in (
        "",
        "/tenders",
        f"/tenders/{tender.id}",
        "/matches",
        "/customers",
        "/customers/new",
        f"/customers/{customer.id}/edit",
        f"/customers/{customer.id}/digest",
        "/prospects",
        "/campaigns",
        "/suppression",
        "/runs",
        "/verticals",
    ):
        response = client.get("/admin" + path)
        assert response.status_code == 200, (path, response.text)


def test_public_lead_and_html_escaping(client, db):
    response = client.get("/")
    assert "Stop searching" in response.text
    data = {
        "csrf": token(response.text),
        "company_name": "<script>Example</script>",
        "email": "lead@example.com",
        "areas_covered": "Wales",
    }
    assert "Thanks — we'll find your first matches" in client.post("/leads", data=data).text
    assert db.scalar(select(Lead)).email == "lead@example.com"
    assert client.post("/leads", data={**data, "email": "bad"}).status_code == 422


def test_landing_preferences_persist_and_changed_request_invalidates_approval(client, db):
    csrf = token(client.get("/").text)
    data = {
        "csrf": csrf,
        "company_name": "Preference fixture",
        "email": "preferences@example.com",
        "areas_covered": "Greater London",
        "service_categories": ["education", "commercial"],
        "contract_size": "500k_1m",
    }
    assert client.post("/leads", data=data).status_code == 200
    lead = db.scalar(select(Lead))
    assert (
        lead.service_categories == ["education", "commercial"] and lead.contract_size == "500k_1m"
    )
    lead.free_status, lead.approval_fingerprint = "APPROVED", "old-preview"
    db.commit()
    assert client.post("/leads", data={**data, "contract_size": "1m_plus"}).status_code == 200
    assert (
        lead.contract_size == "1m_plus"
        and lead.free_status == "REQUESTED"
        and lead.approval_fingerprint is None
    )


def test_unsubscribe_immediate_and_idempotent(client, prospect, db):
    url = f"/unsubscribe/{prospect.unsubscribe_token}"
    for _ in range(2):
        response = client.get(url)
        assert response.status_code == 200 and "unsubscribed" in response.text
    assert db.scalar(select(Suppression)).email == prospect.email
    assert len(db.scalars(select(Suppression)).all()) == 1
    assert client.post(url, data={"List-Unsubscribe": "One-Click"}).status_code == 200
    assert client.get("/unsubscribe/not-a-real-token").status_code == 404


def test_complete_admin_campaign_flow(client, db, settings, tender):
    csrf = login(client, settings)
    csv = (Path(__file__).parent.parent / "data/sample_prospects.csv").read_text()
    result = client.post(
        "/admin/actions/import-prospects",
        data={"csrf": csrf},
        files={"file": ("prospects.csv", csv, "text/csv")},
    )
    assert result.status_code == 200
    prospect = db.scalar(select(Prospect).where(Prospect.email == "info@example.com"))
    # No key means review required, never auto-approved.
    client.post("/admin/actions/verify-prospect", data={"csrf": csrf, "id": prospect.id})
    assert prospect.verification_status == "REVIEW_REQUIRED"
    result = client.post(
        "/admin/actions/approve-prospect",
        data={
            "csrf": csrf,
            "id": prospect.id,
            "company_type": "ltd",
            "evidence": "Fictional acceptance evidence: independent registry and corporate inbox checked",
        },
    )
    assert result.status_code == 200
    response = client.post(
        "/admin/actions/create-campaign", data={"csrf": csrf, "name": "Acceptance campaign"}
    )
    assert (
        response.status_code == 200 and "A public cleaning contract that may fit" in response.text
    )
    row = db.scalar(select(OutreachMessage).where(OutreachMessage.prospect_id == prospect.id))
    client.post("/admin/actions/approve-message", data={"csrf": csrf, "id": row.id})
    assert row.status == "APPROVED"
    with patch("app.services.email.provider.SMTPProvider.send") as smtp:
        client.post("/admin/actions/send-campaign", data={"csrf": csrf, "id": row.campaign_id})
    smtp.assert_not_called()
    assert row.previewed_at is not None and row.sent_at is None
    client.get(f"/unsubscribe/{prospect.unsubscribe_token}")
    client.post("/admin/actions/send-campaign", data={"csrf": csrf, "id": row.campaign_id})
    assert row.status == "SUPPRESSED"


def test_customer_preferences_saved(client, settings, customer):
    csrf = login(client, settings)
    result = client.post(
        "/admin/actions/save-customer",
        data={
            "csrf": csrf,
            "id": customer.id,
            "company_name": "Updated Example",
            "email": customer.email,
            "contact_name": "",
            "vertical": "commercial_cleaning",
            "regions": "Wales, South West",
            "nuts_codes": "UKL, UKK",
            "minimum_match_score": "80",
            "digest_hour": "6",
            "monthly_price": "49",
            "active": "on",
            "digest_enabled": "on",
            "founding_customer": "on",
        },
    )
    assert result.status_code == 200
    assert customer.minimum_match_score == 80
    assert customer.regions == ["Wales", "South West"]


def test_login_rate_limit_and_security_headers(client, settings):
    csrf = token(client.get("/admin/login").text)
    for _ in range(10):
        assert (
            client.post(
                "/admin/login", data={"csrf": csrf, "username": "wrong", "password": "wrong"}
            ).status_code
            == 401
        )
    assert (
        client.post(
            "/admin/login", data={"csrf": csrf, "username": "wrong", "password": "wrong"}
        ).status_code
        == 429
    )
    response = client.get("/admin/login")
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"
