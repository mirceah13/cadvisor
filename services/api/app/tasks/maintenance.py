"""
Housekeeping: remove for good the stored copy of files deleted long ago, and
organizations that were deleted and whose waiting period is over.

Deleting a file or a submission only hides it. This job is what finally frees
the storage, SOFT_DELETE_RETENTION_DAYS after the deletion. The database row
stays (name, size, SHA-256, who uploaded it), marked with purged_at, so an old
analysis can still say which file it read.

It runs daily when PURGE_DELETED_FILES is on, and by hand at any time:

    python -m app.tasks.maintenance            # what would be removed
    python -m app.tasks.maintenance --purge    # remove it
"""
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from celery.utils.log import get_task_logger

from app.core import audit
from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.database import SessionLocal
from sqlalchemy import func

from app.models import File, KnowledgeSource, Organization
from app.services.storage import StorageService

logger = get_task_logger(__name__)


def purge_files(db, storage: StorageService, *, dry_run: bool, retention_days: Optional[int] = None,
                now: Optional[datetime] = None, limit: int = 500) -> Dict[str, Any]:
    """
    Remove the stored copy of files deleted more than `retention_days` ago.
    An organization that set its own number of days (Organization.retention_days)
    is held to that instead, unless `retention_days` is passed here.

    Returns {"due", "purged", "failed", "bytes", "files": [names]}. With
    dry_run nothing is removed and "purged" stays 0.
    """
    days = settings.SOFT_DELETE_RETENTION_DAYS if retention_days is None else retention_days
    moment = now or datetime.now(timezone.utc)
    kept_for = days if retention_days is not None else func.coalesce(Organization.retention_days, days)
    # A regulation still in the knowledge base keeps its file, whatever the file row says
    in_use = db.query(KnowledgeSource.file_id).filter(
        KnowledgeSource.file_id.isnot(None), KnowledgeSource.is_deleted == False,  # noqa: E712
    )
    due = db.query(File).join(Organization, Organization.id == File.org_id).filter(
        File.is_deleted == True,  # noqa: E712
        File.deleted_at.isnot(None),
        File.deleted_at + func.make_interval(0, 0, 0, kept_for) < moment,
        File.purged_at.is_(None),
        ~File.id.in_(in_use),
    ).order_by(File.deleted_at).limit(limit).all()

    result = {"due": len(due), "purged": 0, "failed": 0, "bytes": sum(f.size_bytes or 0 for f in due),
              "files": [f.filename for f in due], "dry_run": dry_run, "retention_days": days}
    if dry_run:
        return result

    for file in due:
        # One file per transaction: a failure half way leaves the rest for the next run
        if not storage.delete_file(file.storage_key):
            result["failed"] += 1
            continue
        file.purged_at = datetime.now(timezone.utc)
        audit.record(db, "file.purged", org_id=file.org_id, resource=("file", file.id),
                     details={"name": file.filename, "sha256": file.sha256, "size_bytes": file.size_bytes,
                              "submission_id": file.submission_id,
                              "deleted_at": file.deleted_at.isoformat(), "retention_days": days})
        db.commit()
        result["purged"] += 1
    return result


def purge_organizations(db, storage: StorageService, *, dry_run: bool, now: Optional[datetime] = None) -> Dict[str, Any]:
    """
    Remove for good the organizations that were deleted and whose waiting
    period (ORG_DELETION_GRACE_DAYS) is over: the stored copy of every file,
    then the organization with everything in it. People's accounts stay.

    Returns {"due", "removed", "failed", "organizations": [names]}.
    """
    moment = now or datetime.now(timezone.utc)
    due = db.query(Organization).filter(
        Organization.is_deleted == True,  # noqa: E712
        Organization.purge_after.isnot(None), Organization.purge_after < moment,
    ).order_by(Organization.purge_after).all()
    result = {"due": len(due), "removed": 0, "failed": 0, "organizations": [o.name for o in due], "dry_run": dry_run}
    if dry_run:
        return result

    for organization in due:
        org_id, name = organization.id, organization.name
        keys = [key for (key,) in db.query(File.storage_key).filter(File.org_id == org_id, File.purged_at.is_(None))]
        if not all(storage.delete_file(key) for key in keys):
            # Leave the organization for the next run rather than lose track of files still in storage
            result["failed"] += 1
            logger.error(f"Organization {org_id}: some stored files could not be removed; kept for the next run")
            continue
        # The rows go with the organization: every table that belongs to one deletes with it
        db.query(Organization).filter(Organization.id == org_id).delete(synchronize_session=False)
        db.commit()
        db.expire_all()
        logger.info(f"Organization {org_id} ({name}) removed for good, with {len(keys)} stored files")
        result["removed"] += 1
    return result


def fail_stuck(db, *, now: Optional[datetime] = None, minutes: Optional[int] = None) -> Dict[str, Any]:
    """
    Mark as failed the work that has been "running" longer than any task is
    allowed to run. That happens when a worker dies mid-task (out of memory,
    a restart during a release): nothing is left to record the failure, and
    the screen would show "running" for ever, with no way to start again.

    A task is stopped after an hour at most (task_time_limit), so anything
    older than STUCK_WORK_MINUTES is not being worked on.
    """
    from app.core.i18n import tr_in
    from app.models import AnalysisRun, AnalysisRunStatus, KnowledgeSource, KBSourceStatus, Organization

    now = now or datetime.now(timezone.utc)
    limit = now - timedelta(minutes=minutes or settings.STUCK_WORK_MINUTES)
    runs = (
        db.query(AnalysisRun)
        .filter(AnalysisRun.status.in_([AnalysisRunStatus.PENDING, AnalysisRunStatus.RUNNING]),
                func.coalesce(AnalysisRun.started_at, AnalysisRun.created_at) < limit)
        .all()
    )
    for run in runs:
        organization = db.get(Organization, run.org_id)
        run.status = AnalysisRunStatus.FAILED
        run.finished_at = now
        run.error_message = tr_in(
            getattr(organization, "language", None),
            "The analysis stopped before it finished. Start it again.",
        )
    # Indexing a regulation is several tasks one after another: allow it twice as long
    sources = (
        db.query(KnowledgeSource)
        .filter(KnowledgeSource.status == KBSourceStatus.PROCESSING,
                KnowledgeSource.updated_at < now - 2 * (now - limit))
        .all()
    )
    for source in sources:
        source.status = KBSourceStatus.FAILED
    db.commit()
    result = {"analysis_runs": len(runs), "regulations": len(sources)}
    if runs or sources:
        logger.warning(f"Stuck work marked as failed: {result}")
    return result


@celery_app.task(name="fail_stuck_work")
def fail_stuck_work() -> Dict[str, Any]:
    db = SessionLocal()
    try:
        return fail_stuck(db)
    finally:
        db.close()


@celery_app.task(name="purge_deleted_files")
def purge_deleted_files(dry_run: bool = False) -> Dict[str, Any]:
    """The daily job. Does nothing unless PURGE_DELETED_FILES is on."""
    if not settings.PURGE_DELETED_FILES and not dry_run:
        logger.info("PURGE_DELETED_FILES is off: nothing removed")
        return {"skipped": True}
    db = SessionLocal()
    try:
        result = purge_files(db, StorageService(), dry_run=dry_run)
        logger.info(f"Purge of deleted files: {result['purged']} removed, {result['failed']} failed, {result['due']} due")
        gone = purge_organizations(db, StorageService(), dry_run=dry_run)
        logger.info(f"Purge of deleted organizations: {gone['removed']} removed, {gone['failed']} failed, {gone['due']} due")
        result["organizations"] = gone
        return result
    finally:
        db.close()


if __name__ == "__main__":
    purge = "--purge" in sys.argv[1:]
    session = SessionLocal()
    try:
        outcome = purge_files(session, StorageService(), dry_run=not purge)
        gone = purge_organizations(session, StorageService(), dry_run=not purge)
    finally:
        session.close()
    megabytes = outcome["bytes"] / 1_000_000
    if purge:
        print(f"Removed {outcome['purged']} of {outcome['due']} files ({megabytes:.1f} MB); {outcome['failed']} failed.")
    else:
        print(f"{outcome['due']} files deleted more than {outcome['retention_days']} days ago "
              f"would be removed ({megabytes:.1f} MB). Nothing was changed; add --purge to remove them.")
    for name in outcome["files"]:
        print(f"  {name}")
    if purge:
        print(f"Removed {gone['removed']} of {gone['due']} deleted organizations; {gone['failed']} failed.")
    else:
        print(f"{gone['due']} deleted organizations are past their waiting period and would be removed for good.")
    for name in gone["organizations"]:
        print(f"  {name}")
