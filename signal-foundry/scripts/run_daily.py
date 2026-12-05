import _bootstrap  # noqa: F401

from app.config import get_settings
from app.database import SessionLocal, utcnow
from app.models import JobRun
from app.services.email.digest import daily_digests
from app.services.matching.engine import run_matching
from app.services.procurement.ingestion import ingest


def main() -> int:
    settings = get_settings()
    with SessionLocal() as db:
        pipeline = JobRun(job_name="daily_pipeline")
        db.add(pipeline)
        db.commit()
        stages = []
        try:
            stages.append(ingest(db, settings))
            stages.append(run_matching(db, settings))
            # Never send a stale digest if every source failed or matching failed.
            if stages[0].status != "FAILED" and stages[1].status == "SUCCESS":
                stages.append(daily_digests(db, settings))
            pipeline.status = (
                "FAILED"
                if any(r.status == "FAILED" for r in stages)
                else "PARTIAL"
                if any(r.status == "PARTIAL" for r in stages)
                else "SUCCESS"
            )
            for key in (
                "records_seen",
                "records_inserted",
                "records_updated",
                "matches_created",
                "emails_sent",
            ):
                setattr(pipeline, key, sum(getattr(r, key) for r in stages))
            pipeline.error_message = (
                "; ".join(f"{r.job_name}: {r.error_message}" for r in stages if r.error_message)
                or None
            )
        except Exception as exc:
            db.rollback()
            pipeline.status, pipeline.error_message = "FAILED", type(exc).__name__
        pipeline.finished_at = utcnow()
        db.commit()
        print(
            f"Daily pipeline {pipeline.status}: inserted={pipeline.records_inserted}, matches={pipeline.matches_created}, transmitted={pipeline.emails_sent}; {pipeline.error_message or ''}"
        )
        return 0 if pipeline.status == "SUCCESS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
