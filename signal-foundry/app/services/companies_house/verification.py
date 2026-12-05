import re
import threading
import time
from datetime import timedelta

import httpx
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import utcnow
from app.models import Prospect

_rate_lock = threading.Lock()
_next_request = 0.0


def verify(
    db: Session, prospect: Prospect, settings: Settings, client: httpx.Client | None = None
) -> None:
    global _next_request
    from app.services.outreach.service import eligible

    if (
        prospect.verified_at
        and prospect.verified_company_number == prospect.company_number
        and prospect.verified_at
        > utcnow() - timedelta(hours=settings.company_verification_cache_hours)
        and prospect.verification_status == "VERIFIED"
    ):
        prospect.outreach_eligible = eligible(db, prospect, settings)[0]
        db.commit()
        return

    prospect.outreach_eligible = False
    prospect.manual_approved = False
    prospect.verification_status = "REVIEW_REQUIRED"
    if not settings.companies_house_api_key or not prospect.company_number:
        prospect.verification_evidence = (
            "API key or company number unavailable; independently verify corporate status."
        )
        db.commit()
        return
    number = prospect.company_number.strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{8}", number):
        prospect.verification_evidence = "Invalid company number; review required."
        db.commit()
        return
    with _rate_lock:
        if _next_request > time.monotonic():
            prospect.verification_evidence = "Rate limit cooldown; retry later."
            db.commit()
            return
        _next_request = time.monotonic() + 0.6  # below 600 requests / 5 minutes
    try:
        with httpx.Client(timeout=settings.request_timeout) as owned:
            response = (client or owned).get(
                f"https://api.company-information.service.gov.uk/company/{number}",
                auth=(settings.companies_house_api_key, ""),
            )
        if response.status_code == 429:
            with _rate_lock:
                _next_request = time.monotonic() + max(
                    300, int(response.headers.get("Retry-After", "300"))
                )
            prospect.verification_evidence = "Companies House rate limited; retry after cooldown."
        elif response.status_code == 404:
            prospect.verification_status = "REJECTED"
            prospect.verification_evidence = "Company number not found."
        else:
            response.raise_for_status()
            data = response.json()
            prospect.company_type = str(data.get("type") or "unknown")
            prospect.corporate_status = str(data.get("company_status") or "unknown")
            legal_name = str(data.get("company_name") or "")
            prospect.verification_evidence = f"Companies House {number}: {legal_name}; {prospect.corporate_status}; {prospect.company_type}."

            def comparable(name: str) -> str:
                return re.sub(r"[^a-z0-9]", "", name.lower().replace("limited", "ltd"))

            if (
                prospect.corporate_status != "active"
                or prospect.company_type not in settings.corporate_types
            ):
                prospect.verification_status = "REJECTED"
            elif comparable(legal_name) == comparable(prospect.company_name):
                prospect.verification_status = "VERIFIED"
                prospect.verified_at = utcnow()
                prospect.verified_company_number = number
            else:
                prospect.verification_evidence += (
                    " Imported name differs; independent review required."
                )
    except Exception as exc:
        prospect.verification_evidence = (
            f"Verification unavailable ({type(exc).__name__}); review required."
        )
    prospect.outreach_eligible = eligible(db, prospect, settings)[0]
    db.commit()
