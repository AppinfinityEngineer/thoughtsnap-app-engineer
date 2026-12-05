import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import utcnow
from app.models import Customer, JobRun, Match, Tender, Vertical


@dataclass
class Score:
    score: int
    reasons: list[str]
    actionable: bool


def contains(text: str, phrase: str) -> bool:
    return bool(
        phrase.strip() and re.search(r"(?<!\w)" + re.escape(phrase.strip()) + r"(?!\w)", text, re.I)
    )


def actionable(tender: Tender, settings: Settings, now: datetime | None = None) -> bool:
    now = now or utcnow()
    if tender.status not in {"OPEN", "FUTURE"} or not tender.deadline_at:
        return False
    if tender.deadline_at <= now + timedelta(hours=settings.minimum_deadline_hours):
        return False
    return tender.status != "FUTURE" or tender.deadline_at <= now + timedelta(
        days=settings.future_max_days
    )


def score_tender(
    tender: Tender, customer: Customer, vertical: Vertical, settings: Settings
) -> Score:
    weights, reasons, score = settings.score_weights, [], 0
    cpvs = set(customer.cpv_codes or vertical.cpv_codes)
    common = cpvs.intersection(tender.cpv_codes)
    phrases = list(dict.fromkeys(vertical.positive_phrases + customer.include_keywords))
    title_hits = [p for p in phrases if contains(tender.title, p)]
    description_hits = [p for p in phrases if contains(tender.description, p)]
    if common:
        score += weights["cpv"]
        reasons.append(f"{vertical.name} CPV match: {', '.join(sorted(common))}")
    if title_hits:
        score += weights["title"]
        reasons.append(f"Title includes {title_hits[0]}")
    if description_hits:
        score += weights["description"]
        reasons.append(f"Description includes {description_hits[0]}")
    evidence = bool(common or title_hits or description_hits)
    score = min(score, weights["evidence_cap"])
    all_uk = any(
        r.lower() in {"uk", "uk-wide", "united kingdom", "nationwide"} for r in customer.regions
    )
    region_hit = any(contains(tender.location_text, r) for r in customer.regions)
    nuts_hit = any(n.startswith(p) for n in tender.nuts_codes for p in customer.nuts_codes)
    # NUTS/ITL geographical hierarchy; keep preferences explicit, not inferred from buyer address.
    if evidence and (all_uk or region_hit or nuts_hit):
        score += weights["geography"]
        reasons.append("UK-wide coverage" if all_uk else "Delivery location matches your coverage")
    elif evidence and (customer.regions or customer.nuts_codes):
        score += weights["geography_miss"]
        reasons.append("Delivery location does not confirm your coverage; review required")
    if evidence and tender.sme_suitable:
        score += weights["sme"]
        reasons.append("Marked suitable for SMEs")
    fits_value = True
    if customer.minimum_value is not None or customer.maximum_value is not None:
        amount = tender.value_amount
        if amount is not None and tender.value_currency == "GBP":
            fits_value = (customer.minimum_value is None or amount >= customer.minimum_value) and (
                customer.maximum_value is None or amount <= customer.maximum_value
            )
            if fits_value and evidence:
                score += weights["value"]
                reasons.append("Published GBP value fits your preference")
            elif not fits_value:
                reasons.append("Outside your contract value preference")
        else:
            reasons.append("Value unavailable in GBP; check official notice")
    exclusions = [
        p
        for p in vertical.excluded_keywords + customer.exclude_keywords
        if contains(tender.title + " " + tender.description, p)
    ]
    if exclusions:
        score += weights["excluded"]
        reasons.append(f"Excluded phrase: {exclusions[0]}")
    live = actionable(tender, settings)
    if not live:
        score += weights["deadline"]
        reasons.append("Not actionable: closed, uncertain, or insufficient time to respond")
    elif tender.deadline_at:
        reasons.append(f"Deadline is {(tender.deadline_at - utcnow()).days} days away")
    if tender.status == "FUTURE":
        reasons.append("Future opportunity / engagement: verify response requirements")
    return Score(
        max(0, min(100, score)) if evidence else 0,
        reasons,
        evidence and live and fits_value and not exclusions,
    )


def latest_tenders(db: Session) -> list[Tender]:
    rows = db.scalars(
        select(Tender).order_by(Tender.published_at.desc().nullslast(), Tender.id.desc())
    )
    latest: dict[str, Tender] = {}
    for row in rows:
        latest.setdefault(row.opportunity_key, row)
    return list(latest.values())


def run_matching(db: Session, settings: Settings) -> JobRun:
    run = JobRun(job_name="match")
    db.add(run)
    db.commit()
    try:
        tenders = latest_tenders(db)
        # All older release matches become non-actionable, including a later award/cancellation.
        for match in db.scalars(select(Match)):
            match.actionable = False
        for customer in db.scalars(select(Customer).where(Customer.active.is_(True))):
            vertical = db.get(Vertical, customer.vertical)
            if not vertical:
                continue
            for tender in tenders:
                run.records_seen += 1
                result = score_tender(tender, customer, vertical, settings)
                match = db.scalar(
                    select(Match).where(
                        Match.customer_id == customer.id, Match.tender_id == tender.id
                    )
                )
                if not match and result.score == 0:
                    continue
                if not match:
                    match = Match(customer_id=customer.id, tender_id=tender.id)
                    db.add(match)
                    run.matches_created += 1
                match.score, match.match_reasons, match.actionable = (
                    result.score,
                    result.reasons,
                    result.actionable,
                )
        run.status = "SUCCESS"
        db.commit()
    except Exception as exc:
        db.rollback()
        run.status = "FAILED"
        run.error_message = type(exc).__name__
    run.finished_at = utcnow()
    db.commit()
    return run
