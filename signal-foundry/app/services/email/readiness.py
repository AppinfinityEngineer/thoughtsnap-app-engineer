import hashlib
import json
from types import SimpleNamespace

import httpx
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.models import EmailTest
from app.services.email.provider import Message, transmit_internal_test
from app.services.outreach.proof import TEMPLATE_VERSION, match_prospect, proof_email
from app.services.procurement.canonical import sync_opportunities


def missing_configuration(settings):
    missing = []
    if settings.email_provider not in {"graph", "smtp"}:
        missing.append("EMAIL_PROVIDER (set to graph for this Railway service)")
    provider = "graph" if settings.email_provider == "console" else settings.email_provider
    names = ["smtp_from_email", "smtp_from_name"]
    names += (
        ["graph_tenant_id", "graph_client_id", "graph_client_secret"]
        if provider == "graph"
        else ["smtp_host", "smtp_username", "smtp_password"]
    )
    missing += [name.upper() for name in names if not getattr(settings, name)]
    if not (settings.outreach_test_email or settings.smtp_from_email):
        missing.append("OUTREACH_TEST_EMAIL (or SMTP_FROM_EMAIL)")
    return missing


def configuration_hash(settings):
    # The digest identifies configuration changes without persisting credentials.
    names = [
        "email_provider",
        "graph_tenant_id",
        "graph_client_id",
        "graph_client_secret",
        "smtp_host",
        "smtp_port",
        "smtp_username",
        "smtp_password",
        "smtp_from_email",
        "smtp_from_name",
        "smtp_security",
        "outreach_test_email",
        "public_base_url",
    ]
    return hashlib.sha256(
        json.dumps([TEMPLATE_VERSION] + [getattr(settings, name) for name in names]).encode()
    ).hexdigest()


def test_passed(db, settings):
    if missing_configuration(settings):
        return False
    return (
        db.scalar(
            select(EmailTest.id).where(
                EmailTest.configuration_hash == configuration_hash(settings),
                EmailTest.status == "TEST_SEND_PASS",
                EmailTest.unsubscribe_checked_at.is_not(None),
            )
        )
        is not None
    )


def run_internal_test(db, settings):
    key = configuration_hash(settings)
    existing = db.scalar(select(EmailTest).where(EmailTest.configuration_hash == key))
    if existing and (existing.status != "TEST_SEND_FAIL" or missing_configuration(settings)):
        return existing  # A passed/uncertain attempt cannot be repeated.
    if existing:
        # A new explicit admin click may retry a known pre-transmission failure after it is fixed.
        claim = db.execute(
            update(EmailTest)
            .where(EmailTest.id == existing.id, EmailTest.status == "TEST_SEND_FAIL")
            .values(status="SENDING", error=None)
        )
        if not claim.rowcount:
            db.rollback()
            db.refresh(existing)
            return existing
        test = existing
    else:
        test = EmailTest(
            configuration_hash=key,
            recipient=settings.outreach_test_email or settings.smtp_from_email or "not-configured",
            status="SENDING",
        )
        db.add(test)
    try:
        db.commit()  # Durable claim before provider I/O.
    except IntegrityError:
        db.rollback()
        return db.scalar(select(EmailTest).where(EmailTest.configuration_hash == key))
    missing = missing_configuration(settings)
    if missing:
        test.status, test.error = "TEST_SEND_FAIL", "Missing: " + ", ".join(missing)
        db.commit()
        return test
    attempted = False
    try:
        profile = SimpleNamespace(
            company_name="Thought Snap Labs Ltd",
            coverage_regions=["UK-wide"],
            region="",
            coverage_postcode_areas=[],
            service_categories=["all"],
            minimum_match_score=settings.match_threshold,
        )
        selected = match_prospect(db, profile, settings, sync_opportunities(db))
        if not selected:
            raise ValueError("No current qualifying tender for the production test")
        url = settings.public_base_url.rstrip("/") + "/unsubscribe/" + test.unsubscribe_token
        db.commit()
        # Checks the actual anonymous production routes before provider transmission.
        with httpx.Client(timeout=30, follow_redirects=False) as client:
            for endpoint in (settings.public_base_url.rstrip("/") + "/privacy", url):
                response = client.get(endpoint)
                if response.status_code != 200:
                    raise ValueError("Public privacy or unsubscribe check failed")
        db.refresh(test)
        if not test.unsubscribe_checked_at:
            raise ValueError("Public unsubscribe route did not confirm the internal test token")
        subject, body = proof_email(profile.company_name, *selected, url)
        attempted = True
        receipt = transmit_internal_test(
            Message(test.recipient, subject, body, unsubscribe_url=url), settings
        )
        test.status = "TEST_SEND_PASS" if receipt.transmitted else "TEST_SEND_FAIL"
        test.provider_message_id = receipt.message_id
        test.error = None if receipt.transmitted else "Provider did not accept the internal test"
    except Exception as exc:
        test.status = "UNKNOWN" if attempted else "TEST_SEND_FAIL"
        test.error = (
            f"{type(exc).__name__}: inspect provider result before any retry"
            if attempted
            else str(exc)[:500]
        )
    db.commit()
    return test
