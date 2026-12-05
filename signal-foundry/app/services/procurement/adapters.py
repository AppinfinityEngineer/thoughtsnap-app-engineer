"""Official OCDS 1.1 release/record packages, retaining original releases unchanged."""

import json
import math
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import quote, urljoin, urlparse

import httpx

from app.config import Settings
from app.database import utcnow

FTS = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages"
CF = "https://www.contractsfinder.service.gov.uk/Published/Notices/OCDS/Search"


def date(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(UTC).replace(tzinfo=None) if parsed.tzinfo else parsed
    except ValueError:
        return None


def money(value: Any) -> Decimal | None:
    try:
        amount = Decimal(str(value))
        return amount if amount.is_finite() and amount >= 0 else None
    except InvalidOperation:
        return None


def objects(value: Any) -> list[dict]:
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def mapping(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def json_number(value: str) -> float | str:
    """Preserve overflowing source tokens instead of writing invalid JSON Infinity."""
    number = float(value)
    return number if math.isfinite(number) else value


def release_status(release: dict, deadline: datetime | None) -> str:
    tender = mapping(release.get("tender"))
    status = tender.get("status", "")
    tags = release.get("tag") or []
    if (
        status in {"cancelled", "withdrawn", "unsuccessful", "complete"}
        or "tenderCancellation" in tags
    ):
        return "CLOSED"
    if status == "awarded" or any(
        t in tags for t in ("award", "awardUpdate", "contract", "implementation")
    ):
        return "AWARDED"
    if deadline and deadline <= utcnow():
        return "CLOSED"
    if status in {"planned", "planning"} or "planning" in tags:
        return "FUTURE"
    if status == "active" or any(t in tags for t in ("tender", "tenderUpdate")):
        return "OPEN"
    return "UNKNOWN"


def normalise(release: dict, source: str) -> dict:
    rid, ocid = str(release.get("id") or ""), str(release.get("ocid") or "")
    if not rid or not ocid:
        raise ValueError("OCDS release requires id and ocid")
    tender = mapping(release.get("tender"))
    lots = objects(tender.get("lots"))
    items = objects(tender.get("items")) + [
        item for lot in lots for item in objects(lot.get("items"))
    ]
    cpvs: set[str] = set()
    locations: set[str] = set()
    nuts: set[str] = set()
    for obj in [tender, *lots, *items]:
        classifications = [
            mapping(obj.get("classification")),
            *objects(obj.get("additionalClassifications")),
        ]
        for code in classifications:
            if str(code.get("scheme", "")).upper() == "CPV" and re.match(
                r"^\d{8}", str(code.get("id", ""))
            ):
                cpvs.add(str(code["id"])[:8])
        for loc in [*objects(obj.get("deliveryLocations")), mapping(obj.get("deliveryLocation"))]:
            gazetteer = mapping(loc.get("gazetteer"))
            identifiers = gazetteer.get("identifiers") or []
            if isinstance(identifiers, str):
                identifiers = [identifiers]
            nuts.update(str(x) for x in identifiers)
            if loc.get("description"):
                locations.add(str(loc["description"]))
        for address in [
            mapping(obj.get("deliveryAddress")),
            *objects(obj.get("deliveryAddresses")),
        ]:
            for key in ("locality", "region", "countryName", "postalCode"):
                if address.get(key):
                    locations.add(str(address[key]))
            region = str(address.get("region", ""))
            if re.fullmatch(r"(?:UK|TL)[A-Z0-9]{0,5}", region):
                nuts.add(region)
    # Buyer headquarters are not assumed to be the delivery location.
    buyer = mapping(release.get("buyer"))
    buyers = [p for p in objects(release.get("parties")) if "buyer" in (p.get("roles") or [])]
    buyer_name = buyer.get("name") or (buyers[0].get("name") if buyers else "")
    deadline = date(mapping(tender.get("tenderPeriod")).get("endDate"))
    value = mapping(tender.get("value"))
    min_value = mapping(tender.get("minValue"))
    suitability = mapping(tender.get("suitability"))
    sme = suitability.get("sme")
    if not isinstance(sme, bool):
        sme = tender.get("isSuitableForSme")
    if not isinstance(sme, bool):
        sme = None
    documents = objects(tender.get("documents"))
    host = (
        "www.find-tender.service.gov.uk"
        if source == "fts"
        else "www.contractsfinder.service.gov.uk"
    )
    url = next(
        (
            str(d["url"])
            for d in documents
            if urlparse(str(d.get("url", ""))).hostname == host
            and urlparse(str(d.get("url", ""))).scheme == "https"
            and re.fullmatch(r"/Notice/[^/]+", urlparse(str(d.get("url", ""))).path)
        ),
        "",
    )
    if not url:
        url = (
            f"https://{host}/Notice/{quote(rid, safe='')}"
            if source == "fts"
            else f"https://{host}/Published/Notice/releases/{quote(ocid, safe='')}"
        )
    return {
        "source": source,
        "source_notice_id": rid,
        "ocid": ocid,
        "release_id": rid,
        "title": str(tender.get("title") or "Untitled procurement notice"),
        "description": str(tender.get("description") or ""),
        "buyer_name": str(buyer_name or ""),
        "published_at": date(release.get("date")),
        "deadline_at": deadline,
        "status": release_status(release, deadline),
        "value_amount": money(value.get("amount")),
        "value_currency": value.get("currency"),
        "min_value_amount": money(min_value.get("amount")),
        "procurement_method": tender.get("procurementMethod"),
        "main_procurement_category": tender.get("mainProcurementCategory"),
        "cpv_codes": sorted(cpvs),
        "location_text": ", ".join(sorted(locations)),
        "nuts_codes": sorted(nuts),
        "sme_suitable": sme,
        "source_url": url,
        "raw_json": release,
    }


def unpack(payload: dict) -> Iterator[dict]:
    if isinstance(payload.get("releases"), list):
        yield from objects(payload["releases"])
    elif isinstance(payload.get("records"), list):
        for record in objects(payload["records"]):
            compiled = record.get("compiledRelease")
            if isinstance(compiled, dict):
                yield compiled
            else:
                yield from objects(record.get("releases"))
    else:
        raise ValueError("Expected official OCDS releases[] or records[] package")


class OCDSAdapter:
    source: str
    endpoint: str
    date_param: str

    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        self.settings = settings
        self.client = client

    def normalise(self, release: dict) -> dict:
        return normalise(release, self.source)

    def releases(self) -> Iterator[dict]:
        days = (
            self.settings.fts_lookback_days
            if self.source == "fts"
            else self.settings.cf_lookback_days
        )
        until = utcnow()
        params = {
            "limit": 100,
            self.date_param + "From": (until - timedelta(days=days)).isoformat(timespec="seconds"),
            self.date_param + "To": until.isoformat(timespec="seconds"),
        }
        with httpx.Client(
            timeout=self.settings.request_timeout,
            headers={"Accept": "application/json", "User-Agent": "SignalFoundry/0.1"},
        ) as owned:
            client = self.client or owned
            url = self.endpoint
            visited: set[str] = set()
            for _ in range(self.settings.procurement_max_pages):
                if url in visited:
                    raise ValueError("Repeated pagination URL; source incomplete")
                visited.add(url)
                response = client.get(url, params=params)
                # Do not retry rate limits early. A subsequent scheduled run retries the overlap window.
                response.raise_for_status()
                # FTS uses both Infinity and overflowing exponents for unlimited lots.
                # Retain those source tokens as strings so PostgreSQL accepts the JSON.
                payload = json.loads(response.text, parse_constant=str, parse_float=json_number)
                yield from unpack(payload)
                next_url = mapping(payload.get("links")).get("next")
                if not next_url:
                    return
                url = urljoin(self.endpoint, str(next_url))
                if (
                    urlparse(url).hostname != urlparse(self.endpoint).hostname
                    or urlparse(url).scheme != "https"
                ):
                    raise ValueError("Rejected off-source pagination link")
                params = None
            raise ValueError("Pagination limit reached; increase PROCUREMENT_MAX_PAGES")


class FindATenderAdapter(OCDSAdapter):
    source = "fts"
    endpoint = FTS
    date_param = "updated"


class ContractsFinderAdapter(OCDSAdapter):
    source = "cf"
    endpoint = CF
    date_param = "published"
