"""
Housekeeping: remove for good the stored copy of files deleted long ago.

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
from app.models import File, KnowledgeSource
from app.services.storage import StorageService

logger = get_task_logger(__name__)


def purge_files(db, storage: StorageService, *, dry_run: bool, retention_days: Optional[int] = None,
                now: Optional[datetime] = None, limit: int = 500) -> Dict[str, Any]:
    """
    Remove the stored copy of files deleted more than `retention_days` ago.

    Returns {"due", "purged", "failed", "bytes", "files": [names]}. With
    dry_run nothing is removed and "purged" stays 0.
    """
    days = settings.SOFT_DELETE_RETENTION_DAYS if retention_days is None else retention_days
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=days)
    # A regulation still in the knowledge base keeps its file, whatever the file row says
    in_use = db.query(KnowledgeSource.file_id).filter(
        KnowledgeSource.file_id.isnot(None), KnowledgeSource.is_deleted == False,  # noqa: E712
    )
    due = db.query(File).filter(
        File.is_deleted == True,  # noqa: E712
        File.deleted_at.isnot(None),
        File.deleted_at < cutoff,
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
        return result
    finally:
        db.close()


if __name__ == "__main__":
    purge = "--purge" in sys.argv[1:]
    session = SessionLocal()
    try:
        outcome = purge_files(session, StorageService(), dry_run=not purge)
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
