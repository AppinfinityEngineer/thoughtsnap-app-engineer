"""Stable opportunity identities across release history and conservative publisher aliases."""

import copy
import hashlib
import re
from dataclasses import asdict
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Opportunity, OpportunityIdentity, Tender
from app.services.matching.geography import normalise_location
from app.services.procurement.adapters import normalise


def clean(value: str) -> str:
    return re.sub(r"\W+", "", value.casefold())


def reference(data: dict) -> str:
    raw = data["raw_json"].get("tender", {})
    text = f"{raw.get('id', '')} {data['title']}"
    match = re.search(r"\bCA\d{4,}\b", text, re.I)
    return match[0].upper() if match else ""


def fingerprint(data: dict, lot_scope: str) -> str | None:
    if not data["buyer_name"] or not data["deadline_at"] or data["value_amount"] is None:
        return None
    title = re.sub(r"^[A-Za-z]{1,6}\d{3,}\s*[-:]\s*", "", data["title"])
    material = f"{clean(data['buyer_name'])}|{clean(title)}|{data['deadline_at'].isoformat()}|{data['value_currency']}|{data['value_amount']:.2f}|{lot_scope}"
    return "fingerprint:" + hashlib.sha256(material.encode()).hexdigest()


def variants(tender: Tender):
    raw = tender.raw_json or {}
    lots = raw.get("tender", {}).get("lots") or []
    lots = [lot for lot in lots if isinstance(lot, dict) and lot.get("id") is not None]
    if not lots:
        data = {
            c: getattr(tender, c)
            for c in (
                "source",
                "ocid",
                "title",
                "description",
                "buyer_name",
                "published_at",
                "deadline_at",
                "status",
                "value_amount",
                "value_currency",
                "cpv_codes",
                "location_text",
                "nuts_codes",
                "sme_suitable",
                "source_url",
                "raw_json",
            )
        }
        yield "", "", data
        return
    for lot in lots:
        package = copy.deepcopy(raw)
        body = package["tender"]
        body["lots"] = [lot]
        # Do not attribute another lot's location, CPVs or price to this lot.
        body["items"] = [
            i
            for i in body.get("items", [])
            if str(i.get("relatedLot", "")) == str(lot["id"])
            or (len(lots) == 1 and not i.get("relatedLot"))
        ]
        for field in (
            "value",
            "suitability",
            "tenderPeriod",
            "deliveryAddresses",
            "deliveryAddress",
            "deliveryLocations",
            "classification",
            "additionalClassifications",
        ):
            if field in lot:
                body[field] = lot[field]
            elif len(lots) > 1 and field == "value":
                body.pop(field, None)  # Whole-contract value is not the lot value.
        if lot.get("status") and body.get("status") not in {
            "cancelled",
            "withdrawn",
            "complete",
            "awarded",
            "unsuccessful",
        }:
            body["status"] = lot["status"]
        if len(lots) > 1:
            body["title"] = (
                f"{tender.title} — Lot {lot['id']}: {lot.get('title') or 'See official specification'}"
            )
            body["description"] = str(lot.get("description") or "")
        elif lot.get("description"):
            body["description"] = tender.description + "\n" + lot["description"]
        data = normalise(package, tender.source)
        data["published_at"] = tender.published_at
        data["deadline_at"] = (
            tender.deadline_at if not lot.get("tenderPeriod") else data["deadline_at"]
        )
        if tender.status in {"CLOSED", "AWARDED", "UNKNOWN"}:
            data["status"] = tender.status
        # One published lot and a publisher's un-lotted representation are the same whole opportunity.
        scope = "" if len(lots) == 1 else f"lot:{lot['id']}"
        yield str(lot["id"]), scope, data


def sync_opportunities(db: Session) -> list[Opportunity]:
    tenders = db.scalars(
        select(Tender).order_by(Tender.published_at.asc().nullsfirst(), Tender.id)
    ).all()
    latest = {}
    for tender in tenders:
        latest[(tender.source, tender.ocid)] = tender
    opportunities = db.scalars(
        select(Opportunity).options(joinedload(Opportunity.current_tender))
    ).all()
    identities = db.scalars(
        select(OpportunityIdentity).options(joinedload(OpportunityIdentity.opportunity))
    ).all()
    by_key = {row.key: row.opportunity for row in identities}
    identity_rows = {row.key: row for row in identities}
    for op in opportunities:
        op.active = False
        op.location_confidence = "LOW"
    fingerprints = {}
    closed_families = []
    with db.no_autoflush:
        for tender in sorted(latest.values(), key=lambda t: (t.published_at or datetime.min, t.id)):
            for lot_id, scope, data in variants(tender):
                # Keep an existing lot's identity when a later release adds another lot.
                identity_scope = f"lot:{lot_id}" if lot_id else ""
                primary = f"source:{tender.source}:{tender.ocid}:{identity_scope}"
                keys = [primary, f"ocid:{tender.ocid}:{identity_scope}"]
                ref = reference(data)
                if ref and data["buyer_name"]:
                    keys.append(
                        f"reference:{hashlib.sha256(clean(data['buyer_name']).encode()).hexdigest()}:{ref}:{scope}"
                    )
                linked = list(dict.fromkeys(by_key[k] for k in keys if k in by_key))
                op = min(linked, key=lambda item: item.id or 10**15) if linked else None
                # A later release can provide the missing cross-publisher identifier.
                # Redirect identities, retain old records, and carry forward delivery claims.
                for duplicate in linked:
                    if duplicate is op:
                        continue
                    duplicate.active = False
                    for key, linked_op in list(by_key.items()):
                        if linked_op is duplicate:
                            by_key[key] = op
                            identity_rows[key].opportunity = op
                    for fp_key, (linked_op, source, previous_ref) in list(fingerprints.items()):
                        if linked_op is duplicate:
                            fingerprints[fp_key] = (op, source, previous_ref)
                fp = fingerprint(data, scope)
                if op is None and fp and fp in fingerprints:
                    candidate, previous_source, previous_ref = fingerprints[fp]
                    if previous_source != tender.source and not (
                        ref and previous_ref and ref != previous_ref
                    ):
                        op = candidate
                if op is None:
                    canonical_key = (
                        primary
                        if len(primary) <= 300
                        else "source-hash:" + hashlib.sha256(primary.encode()).hexdigest()
                    )
                    op = Opportunity(
                        canonical_key=canonical_key, current_tender=tender, lot_id=lot_id
                    )
                    db.add(op)
                    opportunities.append(op)
                op.active = True
                location = normalise_location(
                    data["location_text"], data["description"], data["nuts_codes"]
                )
                if (
                    op.published_at is None
                    or (data["published_at"] or datetime.min) >= op.published_at
                ):
                    op.current_tender, op.lot_id = tender, lot_id
                    for field in (
                        "title",
                        "description",
                        "buyer_name",
                        "published_at",
                        "deadline_at",
                        "status",
                        "value_amount",
                        "value_currency",
                        "cpv_codes",
                        "nuts_codes",
                        "sme_suitable",
                        "source_url",
                    ):
                        setattr(op, field, data[field])
                rank = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}
                if rank[location.location_confidence] >= rank.get(op.location_confidence, -1):
                    for field, value in asdict(location).items():
                        setattr(op, field, value)
                keys.append("canonical:" + op.canonical_key)
                for key in keys:
                    if key not in by_key:
                        identity = OpportunityIdentity(key=key, opportunity=op)
                        db.add(identity)
                        identity_rows[key] = identity
                        by_key[key] = op
                if fp:
                    fingerprints[fp] = (op, tender.source, ref)
                if tender.status in {"CLOSED", "AWARDED"}:
                    closed_families.append(
                        (
                            [
                                key.rsplit(":lot:", 1)[0] + ":" if ":lot:" in key else key
                                for key in (keys[:3] if ref else keys[:2])
                            ],
                            data["published_at"] or datetime.min,
                            data["status"],
                        )
                    )
        for prefixes, published_at, status in closed_families:
            for key, op in by_key.items():
                if (
                    any(key.startswith(prefix) for prefix in prefixes)
                    and (op.published_at or datetime.min) <= published_at
                ):
                    op.status = status
    db.flush()
    return [op for op in opportunities if op.active]


def equivalent_opportunity_ids(db: Session, opportunity_id: int) -> set[int]:
    """Include retained records whose identities were merged after an earlier send."""
    aliases = select(OpportunityIdentity.key).where(
        OpportunityIdentity.opportunity_id == opportunity_id,
        OpportunityIdentity.key.startswith("canonical:"),
    )
    return {opportunity_id} | set(
        db.scalars(
            select(Opportunity.id).where(("canonical:" + Opportunity.canonical_key).in_(aliases))
        )
    )
