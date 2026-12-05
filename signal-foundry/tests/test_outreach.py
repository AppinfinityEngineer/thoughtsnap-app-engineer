from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import select

from app.models import OutreachMessage, Prospect
from app.services.companies_house.verification import verify
from app.services.email.provider import Message, Receipt, deliver
from app.services.outreach.service import (
    approve,
    classify_email,
    create_campaign,
    eligible,
    import_csv,
    manual_verify,
    send_campaign,
    suppress,
)


def message(db, prospect, settings):
    campaign = create_campaign(db, "Test campaign", settings)
    return campaign, db.scalar(
        select(OutreachMessage).where(OutreachMessage.campaign_id == campaign.id)
    )


def test_suppression_blocks_previously_approved(db, prospect, settings):
    campaign, row = message(db, prospect, settings)
    assert approve(db, row, settings)
    suppress(db, prospect.email.upper(), "REPLIED_NO")
    with patch("app.services.outreach.service.deliver") as sender:
        send_campaign(db, campaign.id, settings)
        assert not approve(db, row, settings)
    sender.assert_not_called()
    assert row.status == "SUPPRESSED"


@pytest.mark.parametrize(
    "kind,status",
    [
        ("sole-trader", "VERIFIED"),
        ("partnership", "VERIFIED"),
        ("ltd", "REJECTED"),
        ("ltd", "UNVERIFIED"),
        ("ltd", "REVIEW_REQUIRED"),
    ],
)
def test_ineligible_prospect_cannot_be_approved(db, prospect, settings, kind, status):
    prospect.company_type, prospect.verification_status = kind, status
    db.commit()
    campaign, row = message(db, prospect, settings)
    assert not approve(db, row, settings)
    with patch("app.services.outreach.service.deliver") as sender:
        send_campaign(db, campaign.id, settings)
    sender.assert_not_called()
    assert row.status == "BLOCKED"


@pytest.mark.parametrize(
    "address,kind",
    [
        ("Info@example.com", "GENERIC"),
        ("procurement@example.org", "GENERIC"),
        ("rich@example.com", "NAMED"),
        ("info@gmail.com", "UNKNOWN"),
    ],
)
def test_generic_recognition(settings, address, kind):
    assert classify_email(address, settings) == kind


def test_named_remains_blocked_even_after_manual_verification(db, prospect, settings):
    prospect.email = "rich@example.com"
    assert not eligible(db, prospect, settings)[0]
    manual_verify(
        db,
        prospect,
        "ltd",
        "Independently checked corporate status and authorised named business inbox",
        settings,
    )
    assert not eligible(db, prospect, settings)[0]


def test_unverified_manual_corporate_path(db, prospect, settings):
    prospect.verification_status = "REVIEW_REQUIRED"
    prospect.company_type = "unknown"
    prospect.corporate_status = "unknown"
    manual_verify(
        db,
        prospect,
        "llp",
        "Independent corporate registry check at https://example.com/evidence",
        settings,
    )
    assert eligible(db, prospect, settings)[0]
    _, row = message(db, prospect, settings)
    assert approve(db, row, settings)


def test_rejected_cannot_use_manual_override(db, prospect, settings):
    prospect.verification_status = "REJECTED"
    with pytest.raises(ValueError):
        manual_verify(
            db,
            prospect,
            "ltd",
            "Claimed independent evidence not sufficient to bypass rejection",
            settings,
        )


def test_send_disabled_never_calls_smtp(db, prospect, settings, capsys):
    settings.email_provider = "smtp"
    campaign, row = message(db, prospect, settings)
    approve(db, row, settings)
    with patch("app.services.email.provider.SMTPProvider.send") as smtp:
        run = send_campaign(db, campaign.id, settings)
    smtp.assert_not_called()
    assert row.status == "APPROVED" and row.sent_at is None and row.previewed_at
    assert run.emails_sent == 0
    rendered = capsys.readouterr().out
    assert "Official notice:" in rendered and "Value:" in rendered and "/unsubscribe/" in rendered


def test_sample_domains_can_never_transmit(settings):
    settings.send_enabled, settings.email_provider = True, "smtp"
    with patch("app.services.email.provider.SMTPProvider.send") as smtp:
        assert not deliver(
            Message("info@example.com", "Test", "Test"), settings, "marketing"
        ).transmitted
    smtp.assert_not_called()


def test_delivery_rechecks_changed_eligibility(db, prospect, settings):
    campaign, row = message(db, prospect, settings)
    approve(db, row, settings)
    prospect.corporate_status = "dissolved"
    db.commit()
    with patch("app.services.outreach.service.deliver") as sender:
        send_campaign(db, campaign.id, settings)
    sender.assert_not_called()
    assert row.status == "BLOCKED"


def test_no_repeat_outreach_and_run_cap(db, prospect, settings):
    campaign, row = message(db, prospect, settings)
    approve(db, row, settings)
    settings.send_enabled, settings.email_provider = True, "smtp"
    with (
        patch(
            "app.services.outreach.service.deliver", return_value=Receipt(True, "provider-1")
        ) as sender,
        patch("app.services.email.readiness.test_passed", return_value=True),
    ):
        send_campaign(db, campaign.id, settings)
        send_campaign(db, campaign.id, settings)
    assert sender.call_count == 1 and row.status == "SENT"


def test_import_normalises_and_does_not_approve(db, settings):
    data = "company_name,company_number,website,email,region,source_url,notes\nExample Ltd,1234,https://example.com,INFO@example.com,Wales,https://example.com/about,Research\n"
    assert import_csv(db, data, settings) == (1, 0)
    assert import_csv(db, data, settings) == (0, 1)
    prospect = db.scalar(select(Prospect))
    assert prospect.email == "info@example.com" and prospect.company_number == "00001234"
    assert not prospect.outreach_eligible and not prospect.manual_approved


def test_no_credentials_requires_review(db, prospect, settings):
    prospect.verified_at = None
    verify(db, prospect, settings)
    assert prospect.verification_status == "REVIEW_REQUIRED"
    assert not prospect.outreach_eligible


def test_companies_house_basic_auth_and_profile(db, prospect, settings, monkeypatch):
    prospect.verified_at = None
    settings.companies_house_api_key = "fictional-key"
    monkeypatch.setattr("app.services.companies_house.verification._next_request", 0)

    def handler(request):
        assert request.headers["Authorization"].startswith("Basic ")
        assert request.url.path == "/company/12345678"
        return httpx.Response(
            200,
            json={
                "company_name": prospect.company_name.upper(),
                "type": "ltd",
                "company_status": "active",
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        verify(db, prospect, settings, client)
    assert prospect.verification_status == "VERIFIED" and not prospect.manual_approved
    assert not prospect.outreach_eligible  # Registry verification never approves outreach.


def test_companies_house_rate_limit_and_mismatched_name(db, prospect, settings, monkeypatch):
    prospect.verified_at = None
    settings.companies_house_api_key = "fictional-key"
    monkeypatch.setattr("app.services.companies_house.verification._next_request", 0)
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(429))) as client:
        verify(db, prospect, settings, client)
    assert prospect.verification_status == "REVIEW_REQUIRED"
    monkeypatch.setattr("app.services.companies_house.verification._next_request", 0)
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                200,
                json={"company_name": "Different Ltd", "type": "ltd", "company_status": "active"},
            )
        )
    ) as client:
        verify(db, prospect, settings, client)
    assert prospect.verification_status == "REVIEW_REQUIRED"
