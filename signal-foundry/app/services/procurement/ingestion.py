import logging
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import utcnow
from app.models import JobRun, Tender
from app.services.procurement.adapters import (
    ContractsFinderAdapter,
    FindATenderAdapter,
    OCDSAdapter,
)

logger = logging.getLogger(__name__)


def ingest(
    db: Session, settings: Settings, adapters: Iterable[OCDSAdapter] | None = None
) -> JobRun:
    run = JobRun(job_name="ingest")
    db.add(run)
    db.commit()
    errors: list[str] = []
    completed = 0
    existing_rows = {(t.source, t.ocid, t.release_id): t for t in db.scalars(select(Tender))}
    for adapter in (
        adapters
        if adapters is not None
        else [FindATenderAdapter(settings), ContractsFinderAdapter(settings)]
    ):
        try:
            for release in adapter.releases():
                run.records_seen += 1
                try:
                    data = adapter.normalise(release)
                    identity = (data["source"], data["ocid"], data["release_id"])
                    existing = existing_rows.get(identity)
                    if existing:
                        changed = any(
                            getattr(existing, key) != value for key, value in data.items()
                        )
                        for key, value in data.items():
                            setattr(existing, key, value)
                    else:
                        row = Tender(**data)
                        db.add(row)
                        existing_rows[identity] = row
                    if existing and changed:
                        run.records_updated += 1
                    elif not existing:
                        run.records_inserted += 1
                    if run.records_seen % 100 == 0:
                        db.commit()
                except (ValueError, TypeError, KeyError) as exc:
                    errors.append(f"{adapter.source}: invalid release ({type(exc).__name__})")
            db.commit()
            completed += 1
        except Exception as exc:
            db.rollback()
            message = f"{adapter.source}: {type(exc).__name__}; source incomplete, retry ingestion"
            logger.warning(message)
            errors.append(message)
    run.status = (
        "PARTIAL"
        if errors and (completed or run.records_inserted or run.records_updated)
        else "FAILED"
        if errors
        else "SUCCESS"
    )
    run.error_message = "; ".join(errors[:20]) or None
    run.finished_at = utcnow()
    from app.services.procurement.canonical import sync_opportunities

    sync_opportunities(db)
    db.commit()
    return run
