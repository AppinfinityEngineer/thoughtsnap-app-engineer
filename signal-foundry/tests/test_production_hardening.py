import copy
import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import func, select

from app.database import utcnow
from app.models import (
    Customer,
    CustomerDelivery,
    EmailTest,
    Lead,
    Match,
    Opportunity,
    OutreachMessage,
    Prospect,
    Tender,
    Vertical,
)
from app.services.email.digest import digest_matches
from app.services.email.provider import GraphProvider, Message, Receipt
from app.services.email.readiness import configuration_hash, run_internal_test
from app.services.free_matches import approve_free, create_trial, preview_free, send_free
from app.services.matching.engine import run_matching, score_tender
from app.services.matching.geography import normalise_location
from app.services.matching.preferences import realistic_profiles
from app.services.outreach.proof import match_prospect, proof_email
from app.services.outreach.service import (
    BODY,
    SUBJECT,
    approve,
    create_campaign,
    eligible,
    send_campaign,
    suppress,
)
from app.services.procurement.adapters import normalise
from app.services.procurement.canonical import sync_opportunities


@pytest.fixture
def twyford(db):
    records = json.loads(
        (Path(__file__).parent / "fixtures/twyford_real.json").read_text(encoding="utf-8")
    )
    for record in records:
        release = copy.deepcopy(record["release"])
        # Preserve the real fixture; move only the test clock-dependent deadline.
        release["tender"]["tenderPeriod"]["endDate"] = (
            utcnow() + timedelta(days=23)
        ).isoformat() + "Z"
        db.add(Tender(**normalise(release, record["source"])))
    db.commit()
    return records


def test_real_twyford_canonical_dedupe_and_three_distinct_profiles(db, twyford, settings):
    profiles = [Customer(**data) for data in realistic_profiles()]
    db.add_all(profiles)
    db.commit()
    assert run_matching(db, settings).status == "SUCCESS"
    assert db.scalar(select(func.count()).select_from(Opportunity)) == 1
    op = db.scalar(select(Opportunity))
    assert op.postcode == "W3 9PP" and op.region == "London"
    assert op.location_confidence == "HIGH"
    results = {
        p.company_name: db.scalar(select(Match).where(Match.customer_id == p.id)) for p in profiles
    }
    assert results["London Education Cleaning Ltd"].score >= 90
    assert results["London Education Cleaning Ltd"].actionable
    for name in ("South Wales Cleaning Ltd", "North West Facilities Ltd"):
        assert results[name].score < 60 and not results[name].actionable
    count = db.scalar(select(func.count()).select_from(Match))
    run_matching(db, settings)
    assert db.scalar(select(func.count()).select_from(Match)) == count
    assert db.scalar(select(func.count()).select_from(Tender)) == 2  # History kept.


def test_updated_release_updates_existing_recommendation(db, twyford, settings):
    run_matching(db, settings)
    before = db.scalar(select(Match))
    previous_id, previous_op = before.id, before.opportunity_id
    release = copy.deepcopy(twyford[0]["release"])
    release["id"] = "test-update"
    release["date"] = utcnow().isoformat() + "Z"
    release["tender"]["tenderPeriod"]["endDate"] = (utcnow() + timedelta(days=30)).isoformat() + "Z"
    db.add(Tender(**normalise(release, "fts")))
    db.commit()
    run_matching(db, settings)
    after = db.scalar(select(Match).where(Match.id == previous_id))
    assert after.opportunity_id == previous_op
    assert after.notice.deadline_at > utcnow() + timedelta(days=29)
    assert len(db.scalars(select(Opportunity).where(Opportunity.active.is_(True))).all()) == 1


def test_distinct_lots_keep_separate_location_value_and_identity(db, twyford, settings):
    release = copy.deepcopy(twyford[0]["release"])
    release.update(ocid="test-distinct-lots", id="test-lots")
    release["tender"]["id"] = "different-procedure"
    release["tender"]["title"] = "Independent school and hospital cleaning"
    release["tender"]["description"] = "Separate lots"
    release["tender"]["items"] = []
    release["tender"]["lots"] = [
        {
            "id": "1",
            "title": "London school",
            "status": "active",
            "description": "School cleaning in London",
            "deliveryAddresses": [{"postalCode": "W3 9PP"}],
            "value": {"amount": 200000, "currency": "GBP"},
        },
        {
            "id": "2",
            "title": "Cardiff hospital",
            "status": "active",
            "description": "Hospital cleaning in Cardiff",
            "deliveryAddresses": [{"postalCode": "CF10 1AA"}],
            "value": {"amount": 300000, "currency": "GBP"},
        },
    ]
    db.add(Tender(**normalise(release, "fts")))
    db.commit()
    ops = [op for op in sync_opportunities(db) if op.current_tender.ocid == "test-distinct-lots"]
    assert len(ops) == 2
    assert {op.postcode for op in ops} == {"W3 9PP", "CF10 1AA"}
    assert {int(op.value_amount) for op in ops} == {200000, 300000}


def test_postcode_overrides_broad_geography_and_unknown_has_no_points(
    db, tender, customer, settings
):
    tender.location_text = "United Kingdom, Europe, Rest of World, W3 9PP"
    tender.nuts_codes = ["UKL"]  # Contradictory broad code cannot outweigh a delivery postcode.
    tender.description = "Cleaning services"
    customer.regions, customer.nuts_codes = ["Wales"], ["UKL"]
    result = score_tender(tender, customer, db.get(Vertical, customer.vertical), settings)
    assert result.score < 60 and not result.actionable
    assert (
        normalise_location(tender.location_text, tender.description, tender.nuts_codes).region
        == "London"
    )
    tender.location_text, tender.nuts_codes = "United Kingdom, Europe", ["UK"]
    customer.regions, customer.nuts_codes = ["UK-wide"], []
    result = score_tender(tender, customer, db.get(Vertical, customer.vertical), settings)
    assert not any("within UK-wide" in reason for reason in result.reasons)
    assert normalise_location(tender.location_text).location_confidence == "LOW"


@pytest.mark.parametrize(
    "postcode,region", [("CF10 1AA", "South Wales"), ("M1 1AA", "North West"), ("W3 9PP", "London")]
)
def test_required_postcode_normalisation(postcode, region):
    assert normalise_location(postcode).region == region


def test_customer_and_prospect_services_materially_change_relevance(
    db, tender, customer, prospect, settings
):
    vertical = db.get(Vertical, customer.vertical)
    customer.service_categories = ["education"]
    assert score_tender(tender, customer, vertical, settings).actionable
    customer.service_categories = ["healthcare"]
    assert not score_tender(tender, customer, vertical, settings).actionable
    ops = sync_opportunities(db)
    prospect.service_categories = ["education"]
    assert match_prospect(db, prospect, settings, ops)
    prospect.service_categories = ["healthcare"]
    assert match_prospect(db, prospect, settings, ops) is None


def test_proof_first_real_fields_missing_value_and_legacy_preserved(db, prospect, settings):
    prospect.matched_opportunity.value_amount = None
    from app.services.outreach.proof import prospect_score

    result = prospect_score(db, prospect, prospect.matched_opportunity, settings)
    subject, body = proof_email(
        prospect.company_name,
        prospect.matched_opportunity,
        result,
        "https://example.test/unsubscribe/token",
    )
    assert "Value:\nNot stated" in body
    assert prospect.matched_opportunity.title in body
    assert prospect.matched_opportunity.source_url in body
    assert "£49/month" in body
    campaign = create_campaign(db, "Legacy", settings, "legacy")
    message = db.scalar(select(OutreachMessage).where(OutreachMessage.campaign_id == campaign.id))
    assert message.subject == SUBJECT and BODY in message.body


def test_no_match_or_no_manual_approval_is_ineligible(db, prospect, settings):
    prospect.manual_approved = False
    assert not eligible(db, prospect, settings)[0]
    prospect.manual_approved = True
    prospect.matched_opportunity = None
    assert not eligible(db, prospect, settings)[0]


def test_expiring_or_changed_tender_revokes_approval(db, prospect, settings):
    campaign = create_campaign(db, "Change check", settings)
    row = db.scalar(select(OutreachMessage).where(OutreachMessage.campaign_id == campaign.id))
    assert approve(db, row, settings)
    row.opportunity.deadline_at = utcnow() + timedelta(days=3)
    db.commit()
    with patch("app.services.outreach.service.deliver") as send:
        send_campaign(db, campaign.id, settings)
    send.assert_not_called()
    assert row.status == "BLOCKED"


def test_failed_internal_test_blocks_live_campaign(db, prospect, settings):
    campaign = create_campaign(db, "Test gate", settings)
    row = db.scalar(select(OutreachMessage).where(OutreachMessage.campaign_id == campaign.id))
    assert approve(db, row, settings)
    settings.email_provider, settings.send_enabled = "smtp", True
    db.add(
        EmailTest(
            configuration_hash=configuration_hash(settings),
            recipient="test@acceptance.invalid",
            status="TEST_SEND_FAIL",
        )
    )
    db.commit()
    with patch("app.services.outreach.service.deliver") as send:
        result = send_campaign(db, campaign.id, settings)
    assert result.status == "BLOCKED" and result.emails_sent == 0
    send.assert_not_called()


def test_twenty_is_a_hard_limit_even_across_repeated_campaign_runs(db, prospect, settings):
    for index in range(24):
        db.add(
            Prospect(
                company_name=f"Fixture {index} Ltd",
                email=f"info@fixture{index}.invalid",
                company_number="12345678",
                company_type="ltd",
                corporate_status="active",
                verification_status="VERIFIED",
                manual_approved=True,
                source_url="https://fixture.invalid/evidence",
                verification_evidence="Synthetic corporate evidence for regression only",
                coverage_regions=["Wales"],
            )
        )
    db.commit()
    campaign = create_campaign(db, "Cap", settings)
    for row in db.scalars(
        select(OutreachMessage).where(OutreachMessage.campaign_id == campaign.id)
    ).all():
        assert approve(db, row, settings)
    settings.send_enabled, settings.email_provider = True, "smtp"
    settings.outreach_max_per_run = 500  # Runtime mutation cannot bypass the sending-layer cap.
    with (
        patch("app.services.email.readiness.test_passed", return_value=True),
        patch(
            "app.services.outreach.service.deliver", return_value=Receipt(True, "fake-receipt")
        ) as send,
    ):
        first = send_campaign(db, campaign.id, settings)
        second = send_campaign(db, campaign.id, settings)
    assert first.emails_sent == 20 and second.emails_sent == 0 and send.call_count == 20


def test_suppression_rechecked_after_batch_claim(db, prospect, settings):
    campaign = create_campaign(db, "Late opt-out", settings)
    row = db.scalar(select(OutreachMessage).where(OutreachMessage.campaign_id == campaign.id))
    approve(db, row, settings)
    settings.send_enabled, settings.email_provider = True, "smtp"
    real_eligible = eligible
    calls = 0

    def eligibility(*args):
        nonlocal calls
        calls += 1
        if calls == 2:
            suppress(db, prospect.email, "REPLIED_NO")
        return real_eligible(*args)

    with (
        patch("app.services.email.readiness.test_passed", return_value=True),
        patch("app.services.outreach.service.eligible", side_effect=eligibility),
        patch("app.services.outreach.service.deliver") as send,
    ):
        send_campaign(db, campaign.id, settings)
    send.assert_not_called()
    assert row.status == "SUPPRESSED"


def test_trial_converts_without_retyping_and_sends_only_available_matches(db, tender, settings):
    lead = Lead(
        company_name="Test request",
        email="request@acceptance.invalid",
        areas_covered="Wales",
        service_categories=["education"],
        contract_size="any",
    )
    db.add(lead)
    db.commit()
    create_trial(db, lead, settings)
    matches, message, fingerprint = preview_free(db, lead, settings)
    assert lead.customer.trial and not lead.customer.digest_enabled
    assert len(matches) == 1 and lead.customer.service_categories == ["education"]
    approve_free(db, lead, settings, fingerprint)
    assert lead.free_status == "APPROVED"
    with pytest.raises(ValueError, match="no transmission"):
        send_free(db, lead, settings)
    assert db.scalar(select(func.count()).select_from(CustomerDelivery)) == 0


def test_internal_test_missing_credentials_records_failure_without_sending(db, settings):
    with patch("app.services.email.readiness.transmit_internal_test") as send:
        result = run_internal_test(db, settings)
    assert result.status == "TEST_SEND_FAIL" and "GRAPH_CLIENT_SECRET" in result.error
    send.assert_not_called()


def test_graph_requires_provider_acceptance_and_includes_unsubscribe(settings):
    settings.email_provider = "graph"
    settings.graph_tenant_id, settings.graph_client_id, settings.graph_client_secret = (
        "tenant",
        "client",
        "fictional-secret",
    )
    settings.smtp_from_email = "sender@acceptance.invalid"
    token = httpx.Response(
        200,
        json={"access_token": "fictional-token"},
        request=httpx.Request("POST", "https://login.microsoftonline.com"),
    )
    accepted = httpx.Response(202, request=httpx.Request("POST", "https://graph.microsoft.com"))
    with patch("app.services.email.provider.httpx.Client") as client:
        client.return_value.__enter__.return_value.post.side_effect = [token, accepted]
        receipt = GraphProvider(settings).send(
            Message(
                "internal@acceptance.invalid",
                "Proof",
                "Real tender fixture",
                unsubscribe_url="https://site.invalid/unsubscribe/test",
            )
        )
    assert receipt.transmitted and receipt.message_id
    import base64

    mime = base64.b64decode(
        client.return_value.__enter__.return_value.post.call_args.kwargs["content"]
    )
    assert b"List-Unsubscribe:" in mime and b"Real tender fixture" in mime


def test_office_only_does_not_use_broad_building_cpv_to_hide_school_mismatch(
    db, tender, customer, settings
):
    tender.title = "School building cleaning"
    tender.description = "Daily classroom cleaning at a school in Cardiff."
    customer.service_categories = ["commercial"]
    result = score_tender(tender, customer, db.get(Vertical, customer.vertical), settings)
    assert not result.actionable and result.score < 60


def test_adding_second_lot_preserves_original_lot_identity(db, twyford, settings):
    run_matching(db, settings)
    original = db.scalar(select(Match))
    original_id, original_op = original.id, original.opportunity_id
    release = copy.deepcopy(twyford[0]["release"])
    release["id"] = "second-lot-added"
    release["date"] = utcnow().isoformat() + "Z"
    release["tender"]["tenderPeriod"]["endDate"] = (utcnow() + timedelta(days=30)).isoformat() + "Z"
    second = copy.deepcopy(release["tender"]["lots"][0])
    second["id"], second["title"] = "2", "Separate school cleaning lot"
    release["tender"]["lots"].append(second)
    db.add(Tender(**normalise(release, "fts")))
    db.commit()
    run_matching(db, settings)
    assert db.get(Match, original_id).opportunity_id == original_op
    active = db.scalars(select(Opportunity).where(Opportunity.active.is_(True))).all()
    assert len(active) == 2 and {op.lot_id for op in active} == {"1", "2"}


@pytest.mark.parametrize("previous_channel", ["customer", "outreach"])
def test_late_publisher_alias_preserves_previous_delivery_claim(
    db, twyford, customer, settings, previous_channel
):
    cf = db.scalar(select(Tender).where(Tender.source == "contracts_finder"))
    if cf is None:
        cf = db.scalar(select(Tender).where(Tender.source != "fts"))
    raw = copy.deepcopy(cf.raw_json)
    raw["tender"]["id"] = "initially-unlinked"
    cf.raw_json = raw
    cf.title = cf.title.replace("CA18772", "")
    cf.value_amount = None  # No safe cross-publisher fingerprint yet.
    db.commit()
    run_matching(db, settings)
    ops = db.scalars(select(Opportunity).order_by(Opportunity.id)).all()
    assert len(ops) == 2
    previous = ops[-1]
    if previous_channel == "customer":
        match = db.scalar(select(Match).where(Match.opportunity_id == previous.id))
        db.add(
            CustomerDelivery(
                customer_id=customer.id,
                match_id=match.id,
                opportunity_key=previous.canonical_key,
                status="SENT",
            )
        )
    else:
        prospect = Prospect(company_name="Reserved test fixture", email=customer.email)
        db.add(prospect)
        campaign = create_campaign(db, "Historical claim fixture", settings)
        message = db.scalar(
            select(OutreachMessage).where(OutreachMessage.campaign_id == campaign.id)
        )
        message.opportunity, message.status = previous, "SENT"
    db.commit()
    updated = copy.deepcopy(cf.raw_json)
    updated["id"], updated["date"] = "publisher-reference-added", utcnow().isoformat() + "Z"
    updated["tender"]["id"] = "CA18772"
    db.add(Tender(**normalise(updated, cf.source)))
    db.commit()
    run_matching(db, settings)
    assert len(db.scalars(select(Opportunity).where(Opportunity.active.is_(True))).all()) == 1
    assert digest_matches(db, customer, settings) == []


def test_multi_site_contract_requires_all_stated_regions(db, tender, customer, settings):
    tender.location_text = "London, Cardiff"
    tender.description = "School cleaning at sites in London and Cardiff"
    customer.regions, customer.nuts_codes = ["Greater London"], []
    result = score_tender(tender, customer, db.get(Vertical, customer.vertical), settings)
    assert not result.actionable and result.score < 60
    customer.regions = ["Greater London", "Wales"]
    assert score_tender(tender, customer, db.get(Vertical, customer.vertical), settings).actionable


@pytest.mark.parametrize("town", ["Newport", "Acton"])
def test_ambiguous_town_does_not_invent_a_region(town):
    assert normalise_location(town).location_confidence == "LOW"


@pytest.mark.parametrize("uncertain", [False, True])
def test_internal_provider_gate_attempts_exactly_once_and_holds_unknown(
    db, tender, settings, uncertain
):
    settings.email_provider = "graph"
    settings.graph_tenant_id, settings.graph_client_id, settings.graph_client_secret = (
        "tenant",
        "client",
        "test-secret",
    )
    settings.smtp_from_email, settings.outreach_test_email = (
        "sender@acceptance.invalid",
        "internal@acceptance.invalid",
    )
    settings.public_base_url = "https://acceptance.invalid"
    assert not settings.send_enabled

    def public_check(url):
        if "/unsubscribe/" in url:
            row = db.scalar(select(EmailTest))
            row.unsubscribe_checked_at = utcnow()
            db.commit()
        return httpx.Response(200, request=httpx.Request("GET", url))

    with (
        patch("app.services.email.readiness.httpx.Client") as client,
        patch("app.services.email.readiness.transmit_internal_test") as sender,
    ):
        client.return_value.__enter__.return_value.get.side_effect = public_check
        sender.side_effect = TimeoutError if uncertain else None
        sender.return_value = Receipt(True, "accepted-test-reference")
        first = run_internal_test(db, settings)
        second = run_internal_test(db, settings)
    assert sender.call_count == 1 and first.id == second.id
    assert first.status == ("UNKNOWN" if uncertain else "TEST_SEND_PASS")
    message = sender.call_args.args[0]
    assert message.to == settings.outreach_test_email
    assert "Official notice:" in message.text and message.unsubscribe_url


def test_duplicate_opportunity_cannot_send_via_second_campaign(db, prospect, settings):
    first = create_campaign(db, "First", settings)
    second = create_campaign(db, "Second", settings)
    for row in db.scalars(select(OutreachMessage)).all():
        assert approve(db, row, settings)
    settings.send_enabled, settings.email_provider = True, "smtp"
    with (
        patch("app.services.email.readiness.test_passed", return_value=True),
        patch(
            "app.services.outreach.service.deliver", return_value=Receipt(True, "accepted")
        ) as sender,
    ):
        assert send_campaign(db, first.id, settings).emails_sent == 1
        assert send_campaign(db, second.id, settings).emails_sent == 0
    assert sender.call_count == 1
    assert (
        db.scalar(select(OutreachMessage).where(OutreachMessage.campaign_id == second.id)).status
        == "BLOCKED"
    )
