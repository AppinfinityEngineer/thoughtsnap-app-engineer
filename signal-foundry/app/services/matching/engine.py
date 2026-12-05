import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import utcnow
from app.models import Customer, JobRun, Match, Tender, Vertical
from app.services.matching.geography import geographic_fit
from app.services.matching.preferences import CATEGORIES, CATEGORY_CPVS, CATEGORY_TERMS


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
    common = {
        code
        for code in tender.cpv_codes
        if any(
            code.startswith(preferred.rstrip("0"))
            for preferred in cpvs
            if len(preferred.rstrip("0")) >= 2
        )
    }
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
    geo_hit, geo_miss, geo_reason = geographic_fit(tender, customer)
    if evidence and geo_hit:
        score += weights["geography"]
    elif evidence and (
        customer.regions or customer.nuts_codes or getattr(customer, "coverage_postcode_areas", [])
    ):
        score += weights["geography_miss"]
    reasons.append(geo_reason)
    preferences = getattr(customer, "service_categories", None) or []
    service_fit = not preferences or "all" in preferences
    if not service_fit:
        text = tender.title + " " + tender.description
        matched = [
            c
            for c in preferences
            if any(contains(text, term) for term in CATEGORY_TERMS.get(c, []))
            or set(tender.cpv_codes).intersection(CATEGORY_CPVS.get(c, set()))
        ]
        service_fit = bool(matched)
        if matched and evidence:
            score += 10
            reasons.append("Service preference: " + ", ".join(CATEGORIES[c] for c in matched))
        elif not service_fit:
            reasons.append("No evidence of your selected cleaning services")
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
    if geo_miss or not service_fit:
        score = min(score, 49)
    coverage_set = bool(
        customer.regions or customer.nuts_codes or getattr(customer, "coverage_postcode_areas", [])
    )
    if coverage_set and not geo_hit:
        score = min(score, 59)
    return Score(
        max(0, min(100, score)) if evidence else 0,
        reasons,
        evidence
        and live
        and fits_value
        and not exclusions
        and service_fit
        and not geo_miss
        and (geo_hit or not coverage_set),
    )


def latest_tenders(db: Session) -> list[Tender]:
    from app.services.procurement.canonical import sync_opportunities

    return sync_opportunities(db)


def run_matching(db: Session, settings: Settings) -> JobRun:
    run = JobRun(job_name="match")
    db.add(run)
    db.commit()
    try:
        tenders = latest_tenders(db)
        # All older release matches become non-actionable, including a later award/cancellation.
        existing = {(m.customer_id, m.opportunity_id): m for m in db.scalars(select(Match))}
        for match in existing.values():
            match.actionable = False
        for customer in db.scalars(select(Customer).where(Customer.active.is_(True))):
            vertical = db.get(Vertical, customer.vertical)
            if not vertical:
                continue
            for tender in tenders:
                run.records_seen += 1
                result = score_tender(tender, customer, vertical, settings)
                match = existing.get((customer.id, tender.id))
                if not match and result.score == 0:
                    continue
                if not match:
                    match = Match(
                        customer_id=customer.id,
                        opportunity=tender,
                        tender_id=tender.current_tender_id,
                    )
                    db.add(match)
                    run.matches_created += 1
                match.tender_id = tender.current_tender_id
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
