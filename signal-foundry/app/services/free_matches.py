from sqlalchemy import select, update

from app.database import utcnow
from app.models import Customer, Lead
from app.schemas import string_list
from app.services.email.digest import digest_matches, render_digest, send_customer_digest
from app.services.email.provider import can_transmit, reserved_address
from app.services.email.readiness import test_passed
from app.services.matching.engine import run_matching
from app.services.matching.preferences import VALUE_BANDS
from app.services.outreach.proof import evidence_hash


def create_trial(db, lead, settings):
    customer = lead.customer or db.scalar(select(Customer).where(Customer.email == lead.email))
    if customer is None:
        customer = Customer(
            email=lead.email,
            vertical="commercial_cleaning",
            trial=True,
            digest_enabled=False,
            founding_customer=False,
            minimum_match_score=settings.match_threshold,
        )
        db.add(customer)
    if customer.trial:
        customer.company_name = lead.company_name
        customer.regions = string_list(lead.areas_covered)
        customer.service_categories = lead.service_categories
        customer.minimum_value, customer.maximum_value = VALUE_BANDS[lead.contract_size]
        customer.active = True
    lead.customer = customer
    if lead.free_status not in {"SENT", "SENDING", "UNKNOWN"}:
        lead.free_status = "PROFILE_CREATED"
    db.commit()
    result = run_matching(db, settings)
    if result.status != "SUCCESS":
        raise ValueError("Trial profile saved, but matching failed; inspect Runs")


def preview_free(db, lead, settings):
    if not lead.customer:
        return [], None, ""
    matches = digest_matches(db, lead.customer, settings, trial=True)
    message = render_digest(lead.customer, matches)
    return matches, message, evidence_hash(message.subject, message.text)


def approve_free(db, lead, settings, expected):
    if lead.free_status in {"SENT", "SENDING", "UNKNOWN"}:
        raise ValueError("This request has already been sent or needs provider reconciliation")
    matches, _, fingerprint = preview_free(db, lead, settings)
    if not matches:
        raise ValueError("No current qualifying matches; do not fabricate three")
    if expected != fingerprint:
        raise ValueError("Matches changed; preview them again before approval")
    lead.approved_match_ids = [m.id for m in matches]
    lead.approval_fingerprint, lead.free_status = fingerprint, "APPROVED"
    db.commit()


def send_free(db, lead, settings):
    if not can_transmit(settings, "trial") or not test_passed(db, settings):
        raise ValueError("Dry run / provider test gate: no transmission")
    if reserved_address(lead.email):
        raise ValueError("Reserved test addresses cannot receive email")
    matches, _, fingerprint = preview_free(db, lead, settings)
    if (
        not matches
        or fingerprint != lead.approval_fingerprint
        or [m.id for m in matches] != lead.approved_match_ids
    ):
        raise ValueError(
            "Current matches differ from the approved preview; review and approve again"
        )
    claimed = db.execute(
        update(Lead)
        .where(Lead.id == lead.id, Lead.free_status == "APPROVED")
        .values(free_status="SENDING")
    )
    db.commit()
    if not claimed.rowcount:
        raise ValueError("Request is not approved or was already claimed")
    sent = send_customer_digest(db, lead.customer, settings, selected=matches)
    lead.free_status = "SENT" if sent else "UNKNOWN"
    lead.free_sent_at = utcnow() if sent else None
    db.commit()
    return sent
