from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from sqlalchemy import func, select

from app.database import utcnow
from app.models import CustomerDelivery, Match, Tender, Vertical
from app.services.email.digest import digest_matches, render_digest, send_customer_digest
from app.services.email.provider import Receipt
from app.services.matching.engine import run_matching, score_tender


def score(db, tender, customer, settings):
    return score_tender(tender, customer, db.get(Vertical, customer.vertical), settings)


def test_cleaning_cpv_scores_highly(db, tender, customer, settings):
    result = score(db, tender, customer, settings)
    assert result.score >= 90 and result.actionable
    assert any("CPV" in r for r in result.reasons)


def test_cpv_alone_still_strong(db, tender, customer, settings):
    tender.title, tender.description = "General requirement", "See specification"
    assert score(db, tender, customer, settings).score >= 75


def test_unrelated_software_not_recommended(db, tender, customer, settings):
    tender.cpv_codes = ["48000000"]
    tender.title, tender.description = "Software licences", "A clean and modern software interface"
    result = score(db, tender, customer, settings)
    assert result.score == 0 and not result.actionable


def test_expired_and_impossible_deadlines_blocked(db, tender, customer, settings):
    for delta in (-24, 1):
        tender.deadline_at = utcnow() + timedelta(hours=delta)
        assert not score(db, tender, customer, settings).actionable


def test_unknown_deadline_and_awarded_blocked(db, tender, customer, settings):
    tender.deadline_at = None
    assert not score(db, tender, customer, settings).actionable
    tender.deadline_at = utcnow() + timedelta(days=10)
    tender.status = "AWARDED"
    assert not score(db, tender, customer, settings).actionable


def test_region_preference_affects_score(db, tender, customer, settings):
    customer.regions, customer.nuts_codes = ["Wales"], ["UKL"]
    local = score(db, tender, customer, settings).score
    customer.regions, customer.nuts_codes = ["Scotland"], ["UKM"]
    distant = score(db, tender, customer, settings).score
    assert local > distant and distant < customer.minimum_match_score


def test_exclusions_and_values_are_enforced(db, tender, customer, settings):
    customer.exclude_keywords = ["school"]
    assert not score(db, tender, customer, settings).actionable
    customer.exclude_keywords = []
    customer.maximum_value = Decimal("100000")
    assert not score(db, tender, customer, settings).actionable


def test_no_repeat_customer_delivery(db, tender, customer, settings):
    run_matching(db, settings)
    settings.send_enabled = settings.customer_digest_send_enabled = True
    settings.email_provider = "smtp"
    with patch(
        "app.services.email.digest.deliver", return_value=Receipt(True, "test-id")
    ) as sender:
        assert send_customer_digest(db, customer, settings)
        assert not send_customer_digest(db, customer, settings)
    assert sender.call_count == 1
    assert db.scalar(select(CustomerDelivery)).status == "SENT"


def test_new_release_same_opportunity_not_resent(db, tender, customer, settings):
    run_matching(db, settings)
    match = db.scalar(select(Match))
    db.add(
        CustomerDelivery(
            customer_id=customer.id,
            match_id=match.id,
            opportunity_key=tender.opportunity_key,
            status="SENT",
        )
    )
    data = {
        c.name: getattr(tender, c.name)
        for c in Tender.__table__.columns
        if c.name not in {"id", "created_at", "updated_at"}
    }
    data.update(release_id="new-release", published_at=utcnow())
    db.add(Tender(**data))
    db.commit()
    run_matching(db, settings)
    assert digest_matches(db, customer, settings) == []


def test_later_award_invalidates_old_match(db, tender, customer, settings):
    run_matching(db, settings)
    data = {
        c.name: getattr(tender, c.name)
        for c in Tender.__table__.columns
        if c.name not in {"id", "created_at", "updated_at"}
    }
    data.update(release_id="award-release", status="AWARDED", published_at=utcnow())
    db.add(Tender(**data))
    db.commit()
    # Even without rerunning matching, digest checks latest lifecycle state.
    assert digest_matches(db, customer, settings) == []
    run_matching(db, settings)
    assert not any(m.actionable for m in db.scalars(select(Match)))


def test_dry_run_does_not_consume_delivery(db, tender, customer, settings, capsys):
    run_matching(db, settings)
    assert not send_customer_digest(db, customer, settings)
    assert "TenderSignal found 1 opportunity" in capsys.readouterr().out
    assert db.scalar(select(func.count()).select_from(CustomerDelivery)) == 0
    assert len(digest_matches(db, customer, settings)) == 1


def test_customer_email_escaped_and_has_reasons(db, tender, customer, settings):
    tender.title += " <script>alert(1)</script>"
    run_matching(db, settings)
    message = render_digest(customer, digest_matches(db, customer, settings))
    assert "<script>" not in message.html
    assert "CPV match" in message.text
    assert "Thought Snap Labs Ltd" in message.text


def test_ambiguous_smtp_failure_not_retried(db, tender, customer, settings):
    run_matching(db, settings)
    settings.send_enabled = settings.customer_digest_send_enabled = True
    settings.email_provider = "smtp"
    with patch("app.services.email.digest.deliver", side_effect=TimeoutError) as sender:
        assert not send_customer_digest(db, customer, settings)
        assert not send_customer_digest(db, customer, settings)
    assert sender.call_count == 1
    assert db.scalar(select(CustomerDelivery)).status == "FAILED"


def test_cross_source_duplicate_sent_only_once(db, tender, customer, settings):
    data = {
        c.name: getattr(tender, c.name)
        for c in Tender.__table__.columns
        if c.name not in {"id", "created_at", "updated_at"}
    }
    data.update(
        source="cf",
        ocid="different-publisher-id",
        release_id="cf-version",
        title="CA12345 - " + tender.title,
    )
    db.add(Tender(**data))
    db.commit()
    run_matching(db, settings)
    assert len(digest_matches(db, customer, settings)) == 1
    settings.send_enabled = settings.customer_digest_send_enabled = True
    settings.email_provider = "smtp"
    with patch(
        "app.services.email.digest.deliver", return_value=Receipt(True, "test-id")
    ) as sender:
        assert send_customer_digest(db, customer, settings)
        assert not send_customer_digest(db, customer, settings)
    assert sender.call_count == 1
