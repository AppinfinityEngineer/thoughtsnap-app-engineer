import hashlib
import re
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import ROOT, Settings
from app.database import utcnow
from app.models import Customer, CustomerDelivery, JobRun, Match, Tender, Vertical
from app.services.email.provider import Message, can_transmit, deliver
from app.services.matching.engine import latest_tenders, score_tender

templates = Environment(
    loader=FileSystemLoader(ROOT / "app" / "templates"), autoescape=select_autoescape(["html"])
)


def duplicate_fingerprint(tender: Tender) -> str:
    """Conservative cross-publisher duplicate detection; original records stay separate."""
    if not tender.buyer_name or not tender.deadline_at or tender.value_amount is None:
        return tender.opportunity_key
    title = re.sub(r"^[A-Za-z]{1,6}\d{3,}\s*[-:]\s*", "", tender.title).lower()
    title = re.sub(r"\W+", "", title)
    buyer = re.sub(r"\W+", "", tender.buyer_name.lower())
    raw = f"{buyer}|{title}|{tender.deadline_at.isoformat()}|{tender.value_currency}|{tender.value_amount:.2f}"
    return hashlib.sha256(raw.encode()).hexdigest()


def digest_matches(db: Session, customer: Customer, settings: Settings) -> list[Match]:
    if not customer.active or not customer.digest_enabled:
        return []
    vertical = db.get(Vertical, customer.vertical)
    if not vertical:
        return []
    latest_ids = {t.id for t in latest_tenders(db)}
    claimed = set(
        db.scalars(
            select(CustomerDelivery.opportunity_key).where(
                CustomerDelivery.customer_id == customer.id
            )
        )
    )
    delivered_tenders = db.scalars(
        select(Tender)
        .join(Match, Match.tender_id == Tender.id)
        .join(CustomerDelivery, CustomerDelivery.match_id == Match.id)
        .where(CustomerDelivery.customer_id == customer.id)
    ).all()
    fingerprints = {duplicate_fingerprint(tender) for tender in delivered_tenders}
    candidates: list[Match] = []
    for match in db.scalars(select(Match).where(Match.customer_id == customer.id)):
        if match.tender_id not in latest_ids or match.tender.opportunity_key in claimed:
            continue
        result = score_tender(match.tender, customer, vertical, settings)
        match.score, match.match_reasons, match.actionable = (
            result.score,
            result.reasons,
            result.actionable,
        )
        if result.actionable and result.score >= customer.minimum_match_score:
            candidates.append(match)
    unique: list[Match] = []
    for match in sorted(candidates, key=lambda m: (-m.score, m.tender.deadline_at or datetime.max)):
        fingerprint = duplicate_fingerprint(match.tender)
        if fingerprint not in fingerprints:
            unique.append(match)
            fingerprints.add(fingerprint)
    return unique[: settings.digest_max_items]


def render_digest(customer: Customer, matches: list[Match]) -> Message:
    subject = f"TenderSignal found {len(matches)} {'opportunity' if len(matches) == 1 else 'opportunities'} for you"
    context = {"customer": customer, "matches": matches, "subject": subject}
    return Message(
        customer.email,
        subject,
        templates.get_template("email/digest.txt").render(**context),
        templates.get_template("email/digest.html").render(**context),
    )


def send_customer_digest(db: Session, customer: Customer, settings: Settings) -> bool:
    matches = digest_matches(db, customer, settings)
    if not matches:
        return False
    message = render_digest(customer, matches)
    if not can_transmit(settings, "customer"):
        deliver(message, settings, "customer")
        db.commit()
        return False
    deliveries = [
        CustomerDelivery(
            customer_id=customer.id, match_id=m.id, opportunity_key=m.tender.opportunity_key
        )
        for m in matches
    ]
    try:
        db.add_all(deliveries)
        db.commit()  # Durable unique claims before external I/O prevent concurrent/restarted sends.
    except IntegrityError:
        db.rollback()
        return False
    try:
        receipt = deliver(message, settings, "customer")
        for row in deliveries:
            if receipt.transmitted:
                row.status, row.sent_at, row.provider_message_id = (
                    "SENT",
                    utcnow(),
                    receipt.message_id,
                )
            else:
                db.delete(row)  # Reserved demo addresses / console do not consume delivery history.
        db.commit()
        return receipt.transmitted
    except Exception as exc:
        for row in deliveries:
            row.status, row.error = "FAILED", type(exc).__name__
        db.commit()
        return False  # Ambiguous SMTP failures are never automatically retried.


def daily_digests(db: Session, settings: Settings) -> JobRun:
    run = JobRun(job_name="daily_digest")
    db.add(run)
    db.commit()
    errors: list[str] = []
    customers_seen, emails_sent = 0, 0
    local_now = datetime.now(UTC).astimezone(ZoneInfo(settings.digest_timezone))
    for customer in db.scalars(
        select(Customer).where(Customer.active.is_(True), Customer.digest_enabled.is_(True))
    ).all():
        if local_now.hour < customer.digest_hour:
            continue
        customers_seen += 1
        try:
            emails_sent += int(send_customer_digest(db, customer, settings))
            failed = db.scalar(
                select(CustomerDelivery).where(
                    CustomerDelivery.customer_id == customer.id, CustomerDelivery.status == "FAILED"
                )
            )
            if failed:
                errors.append(f"Customer {customer.id}: delivery requires reconciliation")
        except Exception as exc:
            db.rollback()
            errors.append(f"Customer {customer.id}: {type(exc).__name__}")
    run.status = "PARTIAL" if errors else "SUCCESS"
    run.records_seen, run.emails_sent = customers_seen, emails_sent
    run.error_message = "; ".join(errors) or None
    run.finished_at = utcnow()
    db.commit()
    return run
