import copy
import json
from datetime import timedelta
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import func, select

from app.database import utcnow
from app.models import Tender
from app.services.procurement.adapters import (
    ContractsFinderAdapter,
    FindATenderAdapter,
    normalise,
    unpack,
)
from app.services.procurement.ingestion import ingest
from tests.conftest import FixtureAdapter


def test_fts_normalises_official_shape(settings, fts_package):
    row = FindATenderAdapter(settings).normalise(fts_package["releases"][0])
    assert row["cpv_codes"] == ["90910000", "90911200"]
    assert row["nuts_codes"] == ["UKL22"]
    assert "Cardiff" in row["location_text"]
    assert row["buyer_name"] == "Example Academy Trust"
    assert row["status"] == "OPEN"
    assert row["sme_suitable"] is True
    assert row["raw_json"] == fts_package["releases"][0]


def test_cf_normalises_official_shape(settings, cf_package):
    row = ContractsFinderAdapter(settings).normalise(cf_package["releases"][0])
    assert row["source"] == "cf"
    assert row["buyer_name"] == "Example District Council"
    assert row["min_value_amount"] == Decimal("100000")
    assert "South West" in row["location_text"]
    assert row["source_url"].startswith("https://www.contractsfinder.service.gov.uk/Notice/")


def test_duplicate_release_not_inserted_twice(db, settings, fts_package):
    adapter = FixtureAdapter(settings, fts_package["releases"])
    first, second = ingest(db, settings, [adapter]), ingest(db, settings, [adapter])
    assert first.records_inserted == 1
    assert second.records_inserted == second.records_updated == 0
    assert db.scalar(select(func.count()).select_from(Tender)) == 1


def test_changed_release_updated(db, settings, fts_package):
    ingest(db, settings, [FixtureAdapter(settings, fts_package["releases"])])
    updated = copy.deepcopy(fts_package["releases"])
    updated[0]["tender"]["title"] = "Updated cleaning title"
    run = ingest(db, settings, [FixtureAdapter(settings, updated)])
    assert run.records_updated == 1
    assert db.scalar(select(Tender)).title == "Updated cleaning title"


def test_source_failure_isolated(db, settings, fts_package):
    class Broken(ContractsFinderAdapter):
        def releases(self):
            raise httpx.ConnectError("Temporary outage")

    run = ingest(
        db, settings, [Broken(settings), FixtureAdapter(settings, fts_package["releases"])]
    )
    assert run.status == "PARTIAL"
    assert run.records_inserted == 1
    assert "cf" in run.error_message


def test_bad_record_does_not_discard_good_records(db, settings, fts_package):
    run = ingest(
        db, settings, [FixtureAdapter(settings, [{"tender": {}}, *fts_package["releases"]])]
    )
    assert run.status == "PARTIAL"
    assert run.records_inserted == 1


def test_award_and_expiry_classification(fts_package):
    row = fts_package["releases"][0]
    row["tag"] = ["award"]
    assert normalise(row, "fts")["status"] == "AWARDED"
    row["tag"] = ["tender"]
    row["tender"]["tenderPeriod"]["endDate"] = (utcnow() - timedelta(days=1)).isoformat()
    assert normalise(row, "fts")["status"] == "CLOSED"


def test_pagination_and_dates(settings, fts_package):
    requests = []

    def handler(request):
        requests.append(request)
        payload = copy.deepcopy(fts_package)
        if len(requests) == 1:
            payload["links"] = {
                "next": "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?cursor=next"
            }
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert len(list(FindATenderAdapter(settings, client).releases())) == 2
    assert "updatedFrom" in requests[0].url.params
    assert "updatedTo" in requests[0].url.params
    assert requests[1].url.params["cursor"] == "next"


def test_cf_dates_and_no_stages_filter(settings, cf_package):
    def handler(request):
        assert "publishedFrom" in request.url.params
        assert "stages" not in request.url.params
        return httpx.Response(200, json=cf_package)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert len(list(ContractsFinderAdapter(settings, client).releases())) == 1


def test_pagination_rejects_external_hosts(settings, fts_package):
    fts_package["links"] = {"next": "https://attacker.example/steal"}
    with (
        httpx.Client(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, json=fts_package))
        ) as client,
        pytest.raises(ValueError, match="off-source"),
    ):
        list(FindATenderAdapter(settings, client).releases())


def test_record_package_and_defensive_optional_fields(fts_package):
    row = fts_package["releases"][0]
    assert list(unpack({"records": [{"compiledRelease": row}]})) == [row]
    assert normalise({"id": "x", "ocid": "x", "tender": None}, "fts")["status"] == "UNKNOWN"


@pytest.mark.parametrize("source_number", ["Infinity", "-Infinity", "NaN", "1e9999", "-1e9999"])
def test_nonfinite_official_json_is_postgres_safe(settings, source_number):
    content = '{"releases":[{"id":"x","ocid":"y","tender":{"lotDetails":{"maximumLotsBidPerSupplier":NUMBER}}}]}'.replace(
        "NUMBER", source_number
    )
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, text=content))
    ) as client:
        row = list(FindATenderAdapter(settings, client).releases())[0]
    assert row["tender"]["lotDetails"]["maximumLotsBidPerSupplier"] == source_number
    json.dumps(row, allow_nan=False)


def test_finite_json_numbers_keep_numeric_values(settings):
    content = (
        '{"releases":[{"id":"x","ocid":"y","tender":{"value":{"amount":1.25e6,"currency":"GBP"}}}]}'
    )
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, text=content))
    ) as client:
        row = list(FindATenderAdapter(settings, client).releases())[0]
    assert row["tender"]["value"]["amount"] == 1250000.0
    assert normalise(row, "fts")["value_amount"] == Decimal("1250000")


def test_official_notice_link_never_prefers_attachment(fts_package):
    row = fts_package["releases"][0]
    row["tender"]["documents"] = [
        {"url": "https://www.find-tender.service.gov.uk/Notice/Attachment/A-123"}
    ]
    assert normalise(row, "fts")["source_url"].endswith("/Notice/" + row["id"])
