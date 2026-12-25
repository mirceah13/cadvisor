"""
Create the sample project for an organization: a project, one submission with
its building details declared, and the bundled drawing uploaded and queued for
reading, exactly as if a person had done those steps.
"""
import hashlib
import time
from io import BytesIO
from typing import Optional, Tuple
from uuid import UUID

from sqlalchemy.orm import Session

from app import sample
from app.core import audit
from app.core.i18n import tr
from app.models import Project, Submission, User


def existing(db: Session, org_id: UUID) -> Optional[Submission]:
    """The organization's sample submission, if it has one that was not deleted."""
    return db.query(Submission).join(Project, Project.id == Submission.project_id).filter(
        Project.org_id == org_id, Project.is_deleted == False,  # noqa: E712
        Submission.is_deleted == False, Submission.version == sample.MARKER,  # noqa: E712
    ).order_by(Submission.created_at.desc()).first()


def create(db: Session, org_id: UUID, user: User) -> Tuple[Submission, bool]:
    """The sample submission and whether it was made now. Text is in the caller's language."""
    from app.services.file import FileService
    from app.services.storage import StorageService
    from app.tasks.cad import process_cad_file

    found = existing(db, org_id)
    if found:
        return found, False

    content = sample.DRAWING.read_bytes()
    storage_key = f"orgs/{org_id}/uploads/{int(time.time() * 1000)}_{sample.DRAWING_NAME}"
    storage = StorageService()
    storage.client.put_object(storage.bucket_name, storage_key, data=BytesIO(content), length=len(content),
                              content_type="application/dxf")

    project = Project(
        org_id=org_id, created_by=user.id, building_type="commercial",
        name=tr("Sample project: small office"),
        description=tr("A made-up office floor with a few deliberate problems, to try a review from start to finish. "
                       "Delete it whenever you like."),
    )
    db.add(project)
    db.flush()
    audit.record(db, "project.created", org_id=org_id, user=user, resource=("project", project.id),
                 details={"name": project.name, "sample": True})

    submission = Submission(
        project_id=project.id, created_by=user.id, status="draft", version=sample.MARKER,
        name=tr("Ground floor plan"), declared=dict(sample.DECLARED),
        description=tr("Door U2 is on the escape route and is narrower and lower than the regulation asks. "
                       "Run the analysis to see how that is reported."),
    )
    db.add(submission)
    db.flush()
    audit.record(db, "submission.created", org_id=org_id, user=user, resource=("submission", submission.id),
                 details={"name": submission.name, "project": project.name, "project_id": project.id})
    db.commit()

    record = FileService(db).create_file_record(
        org_id=org_id, submission_id=submission.id, filename=sample.DRAWING_NAME, mime_type="application/dxf",
        size=len(content), storage_key=storage_key, uploaded_by=user.id, sha256=hashlib.sha256(content).hexdigest())
    audit.record(db, "file.uploaded", org_id=org_id, user=user, resource=("file", record.id),
                 details={"name": record.filename, "size_bytes": record.size_bytes, "sha256": record.sha256,
                          "submission_id": record.submission_id})
    db.commit()
    try:
        process_cad_file.delay(str(record.id))
    except Exception:  # noqa: BLE001  the file is stored; reading it can be retried from the file's page
        pass
    db.refresh(submission)
    return submission, True
