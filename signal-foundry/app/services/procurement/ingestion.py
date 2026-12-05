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
    for adapter in (
        adapters
        if adapters is not None
        else [FindATenderAdapter(settings), ContractsFinderAdapter(settings)]
    ):
        try:
            for release in adapter.releases():
                run.records_seen += 1
                try:
                    with db.begin_nested():
                        data = adapter.normalise(release)
                        existing = db.scalar(
                            select(Tender).where(
                                Tender.source == data["source"],
                                Tender.ocid == data["ocid"],
                                Tender.release_id == data["release_id"],
                            )
                        )
                        if existing:
                            changed = any(
                                getattr(existing, key) != value for key, value in data.items()
                            )
                            for key, value in data.items():
                                setattr(existing, key, value)
                        else:
                            db.add(Tender(**data))
                    if existing and changed:
                        run.records_updated += 1
                    elif not existing:
                        run.records_inserted += 1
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
    db.commit()
    return run
