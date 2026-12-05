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
from app.services.outreach.proof import evidence_hash, match_prospect, proof_email, prospect_score
from app.services.procurement.canonical import equivalent_opportunity_ids, sync_opportunities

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
    if prospect.email_type != "GENERIC":
        return False, "REVIEW_REQUIRED: only generic corporate inboxes may receive this release"
    if not prospect.manual_approved:
        return False, "Manual prospect approval required"
    if not prospect_score(db, prospect, prospect.matched_opportunity, settings):
        return False, "No genuinely relevant current tender with sufficient time remaining"
    return True, "ELIGIBLE: verified corporate prospect with a current matching tender"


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
    prospect.verified_at = utcnow()
    prospect.verified_company_number = prospect.company_number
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
        "coverage_regions",
        "source_url",
    }
    headers = set(reader.fieldnames or [])
    legacy = {"company_name", "company_number", "website", "email", "region", "source_url", "notes"}
    if headers != legacy and (
        not columns.issubset(headers) or headers - columns - {"service_categories", "notes"}
    ):
        raise ValueError(
            "CSV headers: company_name,company_number,website,email,coverage_regions,source_url,service_categories,notes. Separate regions/services with semicolons."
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


def create_campaign(
    db: Session, name: str, settings: Settings, template: str = "proof_first"
) -> Campaign:
    if template not in {"proof_first", "legacy"}:
        raise ValueError("Unknown campaign template")
    campaign = Campaign(name=name.strip()[:250] or "Initial cleaning outreach", template=template)
    db.add(campaign)
    db.flush()
    refresh_campaign(db, campaign, settings)
    return campaign


def message_copy(campaign, prospect, settings, notice=None):
    notice = notice or prospect.matched_opportunity
    url = settings.public_base_url.rstrip("/") + "/unsubscribe/" + prospect.unsubscribe_token
    if campaign.template == "legacy":
        return SUBJECT, BODY + "\n\nUnsubscribe: " + url
    from app.services.matching.engine import Score

    result = Score(prospect.match_score, prospect.match_reasons, True)
    if not notice:
        return (
            "No qualifying live tender",
            "Blocked: run prospect matching after confirming coverage and services.",
        )
    return proof_email(prospect.company_name, notice, result, url)


def refresh_campaign(db: Session, campaign: Campaign, settings: Settings) -> None:
    opportunities = sync_opportunities(db)
    existing = {
        m.prospect_id: m
        for m in db.scalars(
            select(OutreachMessage).where(OutreachMessage.campaign_id == campaign.id)
        )
    }
    for prospect in db.scalars(select(Prospect)).all():
        match_prospect(db, prospect, settings, opportunities)
        allowed, reason = eligible(db, prospect, settings)
        prospect.outreach_eligible = allowed
        row = existing.get(prospect.id)
        if row and row.status in {"SENT", "SENDING", "UNKNOWN", "FAILED", "SUPPRESSED"}:
            continue
        subject, body = message_copy(campaign, prospect, settings)
        new_hash = evidence_hash(subject, body)
        if row is None:
            row = OutreachMessage(prospect=prospect, campaign_id=campaign.id)
            db.add(row)
        if row.evidence_fingerprint != new_hash or not allowed:
            row.approved = False
        row.subject, row.body, row.evidence_fingerprint = subject, body, new_hash
        row.opportunity, row.match_score, row.match_reasons = (
            prospect.matched_opportunity,
            prospect.match_score,
            prospect.match_reasons,
        )
        row.status = (
            "APPROVED"
            if row.approved and allowed
            else "DRAFT"
            if allowed
            else "SUPPRESSED"
            if reason == "SUPPRESSED"
            else "BLOCKED"
        )
        row.error = None if allowed else reason
    db.commit()


def current_evidence(db, message, settings):
    prior = db.scalar(
        select(OutreachMessage.id).where(
            OutreachMessage.prospect_id == message.prospect_id,
            OutreachMessage.opportunity_id.in_(
                equivalent_opportunity_ids(db, message.opportunity_id)
            ),
            OutreachMessage.id != message.id,
            OutreachMessage.status.in_(["SENT", "SENDING", "UNKNOWN", "FAILED"]),
        )
    )
    if prior:
        return False
    result = prospect_score(db, message.prospect, message.opportunity, settings)
    if not result:
        return False
    campaign = db.get(Campaign, message.campaign_id)
    url = (
        settings.public_base_url.rstrip("/") + "/unsubscribe/" + message.prospect.unsubscribe_token
    )
    subject, body = (
        proof_email(message.prospect.company_name, message.opportunity, result, url)
        if campaign.template == "proof_first"
        else (SUBJECT, BODY + "\n\nUnsubscribe: " + url)
    )
    return message.evidence_fingerprint == evidence_hash(subject, body)


def approve(db: Session, message: OutreachMessage, settings: Settings) -> bool:
    if message.status in {"SENT", "SENDING", "UNKNOWN", "FAILED", "SUPPRESSED"}:
        return False
    allowed, reason = eligible(db, message.prospect, settings)
    if allowed and not current_evidence(db, message, settings):
        allowed, reason = (
            False,
            "Tender or preferences changed; refresh candidates and review the new preview",
        )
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
    transmitting = can_transmit(settings, "marketing")
    if transmitting:
        from app.services.email.readiness import test_passed

        if not test_passed(db, settings):
            run.status, run.error_message, run.finished_at = (
                "BLOCKED",
                "Production internal email test has not passed for this provider configuration",
                utcnow(),
            )
            db.commit()
            return run
    # Serialize claims for this campaign. At most 20 attempts, including uncertain outcomes.
    db.scalar(select(Campaign).where(Campaign.id == campaign_id).with_for_update())
    attempted = len(
        db.scalars(
            select(OutreachMessage.id).where(
                OutreachMessage.campaign_id == campaign_id,
                OutreachMessage.status.in_(["SENT", "SENDING", "UNKNOWN", "FAILED"]),
            )
        ).all()
    )
    limit = max(0, min(20, settings.outreach_max_per_run, 20 - attempted))
    ids = db.scalars(
        select(OutreachMessage.id)
        .where(
            OutreachMessage.campaign_id == campaign_id,
            OutreachMessage.status == "APPROVED",
            OutreachMessage.approved.is_(True),
        )
        .order_by(OutreachMessage.id)
        .limit(limit)
    ).all()
    try:
        if transmitting and ids:
            db.execute(
                update(OutreachMessage)
                .where(OutreachMessage.id.in_(ids), OutreachMessage.status == "APPROVED")
                .values(status="SENDING")
            )
        db.commit()
    except IntegrityError:
        db.rollback()
        for message_id in ids:
            duplicate = db.get(OutreachMessage, message_id)
            if (
                duplicate
                and duplicate.status == "APPROVED"
                and not current_evidence(db, duplicate, settings)
            ):
                duplicate.status, duplicate.approved, duplicate.error = (
                    "BLOCKED",
                    False,
                    "Recipient/opportunity already claimed or evidence changed; reconcile before further outreach",
                )
        run.status, run.error_message, run.finished_at = (
            "BLOCKED",
            "A recipient/opportunity has already been claimed by another campaign; reconcile existing attempts",
            utcnow(),
        )
        db.commit()
        return run
    failed = 0
    for index, message_id in enumerate(ids):
        if index and can_transmit(settings, "marketing"):
            time.sleep(settings.outreach_delay_seconds)
        db.expire_all()
        row = db.get(OutreachMessage, message_id)
        run.records_seen += 1
        allowed, reason = eligible(db, row.prospect, settings)
        if allowed and not current_evidence(db, row, settings):
            allowed, reason = False, "Tender or preferences changed; refresh and reapprove"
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
        try:
            # Read suppression again after the durable claim, immediately before provider handoff.
            db.expire_all()
            allowed, reason = eligible(db, row.prospect, settings)
            if allowed and not current_evidence(db, row, settings):
                allowed, reason = (
                    False,
                    "Tender or preferences changed immediately before transmission",
                )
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
            row.status, row.error = "UNKNOWN" if transmitting else "FAILED", type(exc).__name__
            failed += 1
        db.commit()
    run.status = "PARTIAL" if failed else "SUCCESS"
    run.error_message = (
        "Failed/uncertain sends require reconciliation before retry" if failed else None
    )
    run.finished_at = utcnow()
    db.commit()
    return run


def campaign_summary(db, campaign_id, settings):
    rows = db.scalars(
        select(OutreachMessage).where(OutreachMessage.campaign_id == campaign_id)
    ).all()
    return {
        "Candidates": len(rows),
        "Eligible": sum(eligible(db, r.prospect, settings)[0] for r in rows),
        "Approved": sum(r.approved and r.status == "APPROVED" for r in rows),
        "Sent": sum(r.status == "SENT" for r in rows),
        "Failed": sum(r.status in {"FAILED", "UNKNOWN"} for r in rows),
        "Blocked": sum(r.status == "BLOCKED" for r in rows),
        "Suppressed": sum(r.status == "SUPPRESSED" for r in rows),
    }
