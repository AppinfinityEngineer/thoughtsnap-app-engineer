import hashlib
from datetime import timedelta
from urllib.parse import urlparse

from sqlalchemy import select

from app.database import utcnow
from app.models import Opportunity, Vertical
from app.services.matching.engine import score_tender
from app.services.matching.preferences import prospect_profile

TEMPLATE_VERSION = "proof-first-v1"


def official_notice(url: str) -> bool:
    parsed = urlparse(url)
    return (
        parsed.scheme == "https"
        and parsed.hostname
        in {"www.find-tender.service.gov.uk", "www.contractsfinder.service.gov.uk"}
        and parsed.path.startswith(("/Notice/", "/Published/Notice/releases/"))
    )


def prospect_score(db, prospect, notice, settings):
    if (
        notice is None
        or not notice.active
        or notice.status != "OPEN"
        or not official_notice(notice.source_url)
    ):
        return None
    if not notice.deadline_at or notice.deadline_at < utcnow() + timedelta(
        days=settings.min_outreach_days_to_deadline
    ):
        return None
    vertical = db.get(Vertical, "commercial_cleaning")
    if not vertical:
        return None
    profile = prospect_profile(prospect)
    if not profile.regions and not profile.coverage_postcode_areas:
        return None
    result = score_tender(notice, profile, vertical, settings)
    return (
        result
        if result.actionable
        and result.score >= max(settings.match_threshold, profile.minimum_match_score)
        else None
    )


def match_prospect(db, prospect, settings, opportunities=None):
    candidates = (
        opportunities
        if opportunities is not None
        else db.scalars(select(Opportunity).where(Opportunity.active.is_(True))).all()
    )
    ranked = [
        (notice, result)
        for notice in candidates
        if (result := prospect_score(db, prospect, notice, settings))
    ]
    ranked.sort(key=lambda pair: (-pair[1].score, pair[0].deadline_at, pair[0].id))
    prospect.matched_opportunity = ranked[0][0] if ranked else None
    prospect.match_score = ranked[0][1].score if ranked else 0
    prospect.match_reasons = ranked[0][1].reasons if ranked else []
    return ranked[0] if ranked else None


def formatted_value(notice):
    if notice.value_amount is None:
        return "Not stated"
    currency = (
        "£"
        if notice.value_currency == "GBP"
        else (notice.value_currency or "Currency not stated") + " "
    )
    return f"{currency}{notice.value_amount:,.0f}"


def proof_email(company_name, notice, result, unsubscribe_url):
    subject = f"A public cleaning contract that may fit {company_name}"
    reasons = "\n".join("• " + reason for reason in result.reasons)
    body = f"""Hi,

I’m Rich, founder of SignalFoundry.

I’m building TenderSignal, a service that monitors UK public-sector procurement and filters out the opportunities that are actually relevant to commercial cleaning companies.

I came across this current opportunity which looks potentially relevant based on the services and areas your company covers:

{notice.title}

Buyer:
{notice.buyer_name or "Not stated"}

Location:
{notice.location_text or "Not confirmed"}

Value:
{formatted_value(notice)}

Deadline:
{notice.deadline_at.strftime("%d %B %Y, %H:%M UTC") if notice.deadline_at else "Not stated"}

Why it matched:

{reasons}

Official notice:
{notice.source_url}

If that is useful, reply yes and I’ll send you two more current matches free.

TenderSignal can then keep monitoring automatically. Founding access will be £49/month.

Best,

Rich Price
SignalFoundry
Operated by Thought Snap Labs Ltd

If this isn't relevant to your business, just reply “no” and I won't contact you again.

Unsubscribe: {unsubscribe_url}"""
    return subject, body


def evidence_hash(subject, body):
    return hashlib.sha256((TEMPLATE_VERSION + subject + body).encode()).hexdigest()
