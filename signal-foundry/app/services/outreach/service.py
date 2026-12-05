import csv
import io
import time

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import utcnow
from app.models import Campaign, JobRun, OutreachMessage, Prospect, Suppression
from app.schemas import ProspectInput, normal_email
from app.services.email.provider import Message, can_transmit, deliver

SUBJECT = "3 cleaning contracts you may want to see"
BODY = """Hi,

I’m Rich, founder of SignalFoundry.

I’m building a service called TenderSignal that monitors UK public-sector procurement and filters out the opportunities that are actually relevant to commercial cleaning companies.

Rather than ask you to sign up for anything, I’d like to send you 3 current opportunities that match the type of work and areas your company covers.

If they’re useful, I can keep monitoring for you automatically. Founding access will be £49/month.

If you’d like the free matches, just reply yes and let me know which parts of the UK you cover.

Best,

Rich Price
SignalFoundry
Operated by Thought Snap Labs Ltd

If this isn't relevant to your business, just reply “no” and I won't contact you again."""


def classify_email(email: str, settings: Settings) -> str:
    if "@" not in email:
        return "UNKNOWN"
    local, domain = normal_email(email).rsplit("@", 1)
    if domain in settings.personal_email_domains:
        return "UNKNOWN"
    return "GENERIC" if local in settings.generic_prefixes else "NAMED"


def suppressed(db: Session, email: str) -> bool:
    return (
        db.scalar(select(Suppression.id).where(Suppression.email == normal_email(email)))
        is not None
    )


def suppress(db: Session, email: str, reason: str, company: str | None = None) -> None:
    email = normal_email(email)
    if reason not in {"UNSUBSCRIBED", "REPLIED_NO", "MANUAL", "BOUNCE", "COMPLAINT"}:
        raise ValueError("Invalid suppression reason")
    if not suppressed(db, email):
        try:
            with db.begin_nested():
                db.add(Suppression(email=email, reason=reason, company_name=company))
                db.flush()
        except IntegrityError:
            pass
    prospect = db.scalar(select(Prospect).where(Prospect.email == email))
    if prospect:
        prospect.outreach_eligible = False
        db.execute(
            update(OutreachMessage)
            .where(
                OutreachMessage.prospect_id == prospect.id,
                OutreachMessage.status.in_(["DRAFT", "APPROVED", "BLOCKED"]),
            )
            .values(status="SUPPRESSED", approved=False)
        )
    db.commit()


def eligible(db: Session, prospect: Prospect, settings: Settings) -> tuple[bool, str]:
    if suppressed(db, prospect.email):
        return False, "SUPPRESSED"
    if (
        prospect.company_type not in settings.corporate_types
        or prospect.corporate_status != "active"
    ):
        return False, "Corporate body / active status not verified"
    if prospect.verification_status != "VERIFIED":
        return False, "Corporate verification required"
    if (
        not prospect.source_url.startswith(("https://", "http://"))
        or not prospect.verification_evidence
    ):
        return False, "Source and verification evidence required"
    prospect.email_type = classify_email(prospect.email, settings)
    if prospect.email_type != "GENERIC" and not prospect.manual_approved:
        return False, "Non-generic inbox requires manual approval"
    return True, "Verified corporate prospect"


def manual_verify(
    db: Session, prospect: Prospect, company_type: str, evidence: str, settings: Settings
) -> None:
    if company_type not in settings.corporate_types or len(evidence.strip()) < 20:
        raise ValueError(
            "Choose a permitted corporate type and provide independent evidence (20+ characters)"
        )
    if prospect.verification_status == "REJECTED" or prospect.company_type in {
        "sole-trader",
        "partnership",
    }:
        raise ValueError("Rejected / unincorporated prospects cannot be approved")
    prospect.company_type = company_type
    prospect.corporate_status = "active"
    prospect.verification_status = "VERIFIED"
    prospect.manual_approved = True
    prospect.verification_evidence = (
        f"Manual admin verification at {utcnow().isoformat()}: {evidence.strip()}"
    )
    prospect.outreach_eligible = eligible(db, prospect, settings)[0]
    db.commit()


def import_csv(db: Session, content: str, settings: Settings) -> tuple[int, int]:
    reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
    columns = {
        "company_name",
        "company_number",
        "website",
        "email",
        "region",
        "source_url",
        "notes",
    }
    if set(reader.fieldnames or []) != columns:
        raise ValueError(
            "CSV headers must be: company_name,company_number,website,email,region,source_url,notes"
        )
    # Validate the entire input before persisting anything; do not overwrite prior verification.
    rows = [
        ProspectInput.model_validate({k: (v or "").strip() for k, v in row.items()})
        for row in reader
    ]
    if len(rows) > 5000:
        raise ValueError("Maximum 5000 prospects per import")
    added = skipped = 0
    for row in rows:
        if db.scalar(select(Prospect.id).where(Prospect.email == row.email)):
            skipped += 1
            continue
        prospect = Prospect(
            **row.model_dump(),
            email_type=classify_email(row.email, settings),
            verification_status="REVIEW_REQUIRED",
        )
        db.add(prospect)
        db.flush()
        added += 1
    db.commit()
    return added, skipped


def create_campaign(db: Session, name: str, settings: Settings) -> Campaign:
    campaign = Campaign(name=name.strip()[:250] or "Initial cleaning outreach")
    db.add(campaign)
    db.flush()
    for prospect in db.scalars(select(Prospect)).all():
        allowed, reason = eligible(db, prospect, settings)
        prospect.outreach_eligible = allowed
        url = settings.public_base_url.rstrip("/") + "/unsubscribe/" + prospect.unsubscribe_token
        db.add(
            OutreachMessage(
                prospect_id=prospect.id,
                campaign_id=campaign.id,
                subject=SUBJECT,
                body=BODY + "\n\nUnsubscribe: " + url,
                status="DRAFT"
                if allowed
                else "SUPPRESSED"
                if reason == "SUPPRESSED"
                else "BLOCKED",
                error=None if allowed else reason,
            )
        )
    db.commit()
    return campaign


def approve(db: Session, message: OutreachMessage, settings: Settings) -> bool:
    if message.status in {"SENT", "SENDING", "FAILED", "SUPPRESSED"}:
        return False
    allowed, reason = eligible(db, message.prospect, settings)
    message.approved = allowed
    message.status = (
        "APPROVED" if allowed else "SUPPRESSED" if reason == "SUPPRESSED" else "BLOCKED"
    )
    message.error = None if allowed else reason
    db.commit()
    return allowed


def send_campaign(db: Session, campaign_id: int, settings: Settings) -> JobRun:
    run = JobRun(job_name="outreach")
    db.add(run)
    db.commit()
    ids = db.scalars(
        select(OutreachMessage.id)
        .where(
            OutreachMessage.campaign_id == campaign_id,
            OutreachMessage.status == "APPROVED",
            OutreachMessage.approved.is_(True),
        )
        .order_by(OutreachMessage.id)
        .limit(settings.outreach_max_per_run)
    ).all()
    failed = 0
    for index, message_id in enumerate(ids):
        if index and can_transmit(settings, "marketing"):
            time.sleep(settings.outreach_delay_seconds)
        db.expire_all()
        row = db.get(OutreachMessage, message_id)
        run.records_seen += 1
        allowed, reason = eligible(db, row.prospect, settings)
        if not allowed:
            row.status, row.approved, row.error = (
                "SUPPRESSED" if reason == "SUPPRESSED" else "BLOCKED",
                False,
                reason,
            )
            db.commit()
            continue
        url = (
            settings.public_base_url.rstrip("/") + "/unsubscribe/" + row.prospect.unsubscribe_token
        )
        message = Message(row.prospect.email, row.subject, row.body, unsubscribe_url=url)
        transmitting = can_transmit(settings, "marketing")
        if transmitting:
            claimed = db.execute(
                update(OutreachMessage)
                .where(
                    OutreachMessage.id == row.id,
                    OutreachMessage.status == "APPROVED",
                    OutreachMessage.approved.is_(True),
                )
                .values(status="SENDING")
            )
            db.commit()
            if not claimed.rowcount:
                continue
        try:
            # Read suppression again after the durable claim, immediately before provider handoff.
            db.expire_all()
            allowed, reason = eligible(db, row.prospect, settings)
            if not allowed:
                row.status, row.approved, row.error = (
                    "SUPPRESSED" if reason == "SUPPRESSED" else "BLOCKED",
                    False,
                    reason,
                )
            else:
                receipt = deliver(message, settings, "marketing")
                if receipt.transmitted:
                    row.status, row.sent_at, row.provider_message_id = (
                        "SENT",
                        utcnow(),
                        receipt.message_id,
                    )
                    run.emails_sent += 1
                else:
                    row.status, row.previewed_at = "APPROVED", utcnow()
        except Exception as exc:
            row.status, row.error = "FAILED", type(exc).__name__
            failed += 1
        db.commit()
    run.status = "PARTIAL" if failed else "SUCCESS"
    run.error_message = (
        "Failed/uncertain sends require reconciliation before retry" if failed else None
    )
    run.finished_at = utcnow()
    db.commit()
    return run
