"""
File Management API endpoints
Handles upload, download, and file operations
"""

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from fastapi.responses import StreamingResponse, JSONResponse
from sqlalchemy.orm import Session
from typing import List, Optional
from uuid import UUID
from pydantic import BaseModel, Field
import hashlib
from datetime import datetime, timedelta, timezone

from app.core import audit
from app.core.database import get_db
from app.core.security import get_current_user
from app.core.rbac import require, enforce_upload_limits
from app.core.org import get_current_org_id
from app.models import User, File as FileModel
from app.services.file import FileService
from app.services.storage import StorageService
from app.tasks.cad import process_cad_file

from app.core.hardening import throttle

router = APIRouter(redirect_slashes=False)

# What the product reads: drawings, and the documents a regulation or a submission comes as.
# The check is on the name because browsers send drawings as application/octet-stream.
UPLOAD_EXTENSIONS = {"dwg", "dxf", "ifc", "pdf", "doc", "docx", "txt", "md", "png", "jpg", "jpeg"}


def _require_supported_type(filename: Optional[str]) -> str:
    """The file's extension; 415 unless it is of a kind the product reads."""
    extension = (filename or "").rsplit(".", 1)[-1].lower() if "." in (filename or "") else ""
    if extension not in UPLOAD_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="This file type is not supported. Upload " + ", ".join(sorted(UPLOAD_EXTENSIONS)).upper() + ".",
        )
    return extension


def _require_safe_content(extension: str, head: bytes, data) -> dict:
    """The scan record of a file whose content fits its name and is clean; the refusal otherwise."""
    from app.services import upload_safety
    try:
        return upload_safety.check(extension, head, data)
    except upload_safety.Refused as refused:
        raise HTTPException(status_code=refused.status_code, detail=refused.detail)


def _record_scan(db: Session, file_record, scan: dict) -> None:
    file_record.scan_status = scan["status"]
    file_record.scan_result = {"detail": scan["detail"]} if scan.get("detail") else None
    db.commit()


def _safe_filename(filename: Optional[str]) -> str:
    """Basename only, conservative character set, bounded length."""
    import os
    import re
    name = os.path.basename((filename or "").replace("\\", "/")).strip()
    name = re.sub(r"[^\w.\- ()]", "_", name, flags=re.UNICODE).lstrip(".")
    if not name:
        name = "upload"
    if len(name) > 200:
        stem, ext = os.path.splitext(name)
        name = stem[: 200 - len(ext)] + ext
    return name


def _record_upload(db: Session, org_id: UUID, user: User, file_record) -> None:
    """The upload in the audit trail, with the hash that identifies exactly this file."""
    audit.record(db, "file.uploaded", org_id=org_id, user=user, resource=("file", file_record.id),
                 details={"name": file_record.filename, "size_bytes": file_record.size_bytes,
                          "sha256": file_record.sha256, "submission_id": file_record.submission_id})
    db.commit()


def _require_submission_in_org(db: Session, submission_id: Optional[UUID], org_id: UUID) -> None:
    """404 unless the submission belongs to a project of the caller's organization."""
    if submission_id is None:
        return
    from app.models import Submission, Project
    found = db.query(Submission.id).join(Project).filter(
        Submission.id == submission_id,
        Project.org_id == org_id,
        Submission.is_deleted == False,  # noqa: E712
    ).first()
    if not found:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Submission not found"
        )

def _file_to_replace(db: Session, replaces, submission_id: Optional[UUID], org_id: UUID):
    """The file a revision takes the place of: a live file of the same submission, or None when none is named."""
    if not replaces:
        return None
    try:
        file_id = UUID(str(replaces))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="replaces must be a file id")
    old = db.query(FileModel).filter(FileModel.id == file_id, FileModel.org_id == org_id,
                                     FileModel.is_deleted == False).first()  # noqa: E712
    if old is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="The file to replace was not found")
    if submission_id is None or old.submission_id != submission_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="A revision replaces a file of the same submission")
    return old


def _replace(db: Session, org_id: UUID, user: User, new, old) -> None:
    """The new file takes the old one's place. The old one is kept, as a deleted file is, and stays in the record."""
    if old is None:
        return
    if new.sha256 and new.sha256 == old.sha256:
        # the same bytes again: nothing was revised, so nothing is replaced
        new.is_deleted = True
        new.deleted_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="This is the same file as the one it would replace: nothing has changed in it")
    new.replaces_id = old.id
    old.is_deleted = True
    old.deleted_at = datetime.now(timezone.utc)
    audit.record(db, "file.replaced", org_id=org_id, user=user, resource=("file", new.id),
                 details={"name": new.filename, "sha256": new.sha256, "replaces": old.filename,
                          "replaces_id": old.id, "replaces_sha256": old.sha256, "revision": _revision(db, new),
                          "submission_id": new.submission_id})
    db.commit()


def _revision(db: Session, file) -> int:
    """1 for a first upload, 2 for the file that replaced it, and so on."""
    number, current = 1, file
    while current is not None and current.replaces_id is not None and number < 50:
        current = db.query(FileModel).filter(FileModel.id == current.replaces_id).first()
        number += 1
    return number


# Request/Response Models
class PreSignUploadRequest(BaseModel):
    """Request for pre-signed upload URL"""
    filename: str = Field(..., max_length=255, description="Original filename")
    mime_type: str = Field(..., description="MIME type")
    size: int = Field(..., gt=0, description="File size in bytes")
    submission_id: Optional[UUID] = Field(None, description="Optional submission ID")


class PreSignUploadResponse(BaseModel):
    """Response with pre-signed upload URL"""
    upload_url: str
    storage_key: str
    expires_in: int = Field(default=900, description="URL expiry in seconds")


class CompleteUploadRequest(BaseModel):
    """Request to complete file upload"""
    storage_key: str
    filename: str
    mime_type: str
    size: int
    sha256: Optional[str] = None
    submission_id: Optional[UUID] = None
    replaces: Optional[UUID] = Field(None, description="The file of the same submission this one is a revision of")


class FileResponse(BaseModel):
    """File record response"""
    id: UUID
    filename: str
    mime_type: str
    size: int
    storage_key: str
    sha256: Optional[str]
    uploaded_by: UUID
    submission_id: Optional[UUID]
    status: str
    created_at: str
    file_metadata: Optional[dict] = Field(None, description="Parsed CAD/BIM metadata")
    replaces_id: Optional[UUID] = None
    revision: int = Field(1, description="1 for a first upload, 2 for the file that replaced it, and so on")
    
    class Config:
        from_attributes = True


class DownloadUrlResponse(BaseModel):
    """Download URL response"""
    download_url: str
    expires_in: int = 900


@router.post("/presign-upload", dependencies=[Depends(throttle("upload", 60)), Depends(require("submission:update"))], response_model=PreSignUploadResponse)
def presign_upload(
    request: PreSignUploadRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Generate a pre-signed URL for direct upload to MinIO
    
    - Validates file type and size
    - Returns URL valid for 15 minutes
    - Files are isolated by organization
    """
    # Get user's organization
    if not current_user.org_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization"
        )
    
    org_id = get_current_org_id(current_user, db)
    
    # The plan's per-file and total storage limits apply before anything is uploaded
    enforce_upload_limits(db, org_id, request.size)

    # Generate upload URL
    file_service = FileService(db)
    upload_url, storage_key, error = file_service.generate_upload_url(
        org_id=org_id,
        filename=request.filename,
        mime_type=request.mime_type,
        size=request.size
    )
    
    if error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error
        )
    
    return PreSignUploadResponse(
        upload_url=upload_url,
        storage_key=storage_key,
        expires_in=900
    )


@router.post("/upload", dependencies=[Depends(throttle("upload", 60)), Depends(require("submission:update"))])
async def upload_file(
    file: UploadFile = File(...),
    submission_id: Optional[str] = Form(None),
    replaces: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Direct file upload via API (proxy to MinIO)
    
    - Upload file through API instead of presigned URL
    - Avoids CORS and signature issues
    - Returns file record after upload
    """
    # Get user's organization
    if not current_user.org_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization"
        )
    
    org_id = get_current_org_id(current_user, db)
    
    # Validate the target submission before storing anything
    try:
        submission_uuid = UUID(submission_id) if submission_id else None
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="submission_id must be a UUID"
        )
    _require_submission_in_org(db, submission_uuid, org_id)
    replaced = _file_to_replace(db, replaces, submission_uuid, org_id)

    safe_name = _safe_filename(file.filename)
    extension = _require_supported_type(safe_name)

    # Read file content, refusing anything over the configured limit
    from app.core.config import settings
    max_bytes = settings.MAX_UPLOAD_SIZE_BYTES
    content = await file.read(max_bytes + 1)
    file_size = len(content)
    if file_size > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File exceeds the maximum upload size"
        )
    enforce_upload_limits(db, org_id, file_size)
    # A name is only a claim: the content must be that kind of file, and clean
    scan = _require_safe_content(extension, content, content)

    # Calculate SHA256
    sha256_hash = hashlib.sha256(content).hexdigest()
    
    # Upload to MinIO
    storage_service = StorageService()
    # Add timestamp to make storage_key unique
    import time
    timestamp = int(time.time() * 1000)
    storage_key = f"orgs/{org_id}/uploads/{timestamp}_{safe_name}"
    
    try:
        from io import BytesIO
        storage_service.client.put_object(
            storage_service.bucket_name,
            storage_key,
            data=BytesIO(content),
            length=file_size,
            content_type=file.content_type or "application/octet-stream"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to upload file: {str(e)}"
        )
    
    # Create file record
    file_service = FileService(db)

    file_record = file_service.create_file_record(
        org_id=org_id,
        submission_id=submission_uuid,
        filename=safe_name,
        mime_type=file.content_type or "application/octet-stream",
        size=file_size,
        storage_key=storage_key,
        uploaded_by=current_user.id,
        sha256=sha256_hash
    )
    _record_scan(db, file_record, scan)
    _record_upload(db, org_id, current_user, file_record)
    _replace(db, org_id, current_user, file_record, replaced)
    
    # Trigger background processing for CAD files
    if _is_cad_file(file.content_type, file.filename):
        try:
            process_cad_file.delay(str(file_record.id))
        except Exception as e:
            # Log but don't fail the upload
            print(f"Failed to queue CAD processing: {e}")
    
    return FileResponse(
        id=file_record.id,
        filename=file_record.filename,
        mime_type=file_record.mime_type,
        size=file_record.size_bytes,
        storage_key=file_record.storage_key,
        sha256=file_record.sha256,
        uploaded_by=file_record.uploaded_by,
        submission_id=file_record.submission_id,
        created_at=str(file_record.created_at),
        status=file_record.scan_status or "pending",
        file_metadata=file_record.parsed_metadata,
        replaces_id=file_record.replaces_id, revision=_revision(db, file_record),
    )

@router.post("/complete-upload", dependencies=[Depends(require("submission:update"))], response_model=FileResponse)
def complete_upload(
    request: CompleteUploadRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Complete file upload and create database record
    
    - Called after client successfully uploads to pre-signed URL
    - Creates file record in database
    - Triggers background scan and processing
    """
    if not current_user.org_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization"
        )
    
    org_id = get_current_org_id(current_user, db)

    # The object must live in this organization's upload area and actually exist;
    # otherwise a client could register (and then download) another org's object.
    prefix = f"orgs/{org_id}/uploads/"
    if not request.storage_key.startswith(prefix) or ".." in request.storage_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid storage key"
        )
    _require_submission_in_org(db, request.submission_id, org_id)
    replaced = _file_to_replace(db, request.replaces, request.submission_id, org_id)
    extension = _require_supported_type(request.filename)
    try:
        storage_service = StorageService()
        stored = storage_service.client.stat_object(storage_service.bucket_name, request.storage_key)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded object not found"
        )
    # Trust the size storage reports, not the one the client claims
    request.size = stored.size
    try:
        enforce_upload_limits(db, org_id, stored.size)
    except HTTPException:
        # Over the plan's limits: do not keep the object
        storage_service.delete_file(request.storage_key)
        raise
    # The browser put this object in storage itself: read it back before trusting it
    body = storage_service.get_object_stream(request.storage_key)
    try:
        chunks = body.stream(1 << 20)
        first = next(chunks, b"")

        def whole():
            yield first
            yield from chunks

        scan = _require_safe_content(extension, first, whole())
    except HTTPException:
        storage_service.delete_file(request.storage_key)
        raise
    finally:
        body.close()
        body.release_conn()

    # Create file record
    file_service = FileService(db)
    file_record = file_service.create_file_record(
        org_id=org_id,
        submission_id=request.submission_id,
        filename=request.filename,
        mime_type=request.mime_type,
        size=request.size,
        storage_key=request.storage_key,
        uploaded_by=current_user.id,
        sha256=request.sha256
    )
    _record_scan(db, file_record, scan)
    _record_upload(db, org_id, current_user, file_record)
    _replace(db, org_id, current_user, file_record, replaced)
    
    # Trigger background processing for CAD files
    if _is_cad_file(request.mime_type, request.filename):
        try:
            task = process_cad_file.delay(str(file_record.id))
            # Store task ID in parsed_metadata for tracking
            file_record.parsed_metadata = file_record.parsed_metadata or {}
            file_record.parsed_metadata["processing_task_id"] = task.id
            db.commit()
        except Exception as e:
            # Log error but don't fail upload
            print(f"Failed to queue CAD processing task: {e}")
    
    return FileResponse(
        id=file_record.id,
        filename=file_record.filename,
        mime_type=file_record.mime_type,
        size=file_record.size_bytes,
        storage_key=file_record.storage_key,
        sha256=file_record.sha256,
        uploaded_by=file_record.uploaded_by,
        submission_id=file_record.submission_id,
        status=file_record.scan_status or "pending",
        created_at=file_record.created_at.isoformat(),
        replaces_id=file_record.replaces_id, revision=_revision(db, file_record),
        file_metadata=file_record.parsed_metadata
    )


@router.get("/{file_id}/download")
def download_file(
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Stream a file directly from MinIO through the API.

    Avoids presigned URLs which require the Host header to match the
    endpoint used for signing — a problem in Docker where the internal
    hostname (minio:9000) differs from the external one (localhost:9002).
    """
    if not current_user.org_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization"
        )

    org_id = get_current_org_id(current_user, db)

    file_service = FileService(db)
    storage = StorageService()

    file_record = file_service.get_file(file_id=file_id, org_id=org_id)
    if not file_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found or access denied"
        )

    try:
        response = storage.get_object_stream(file_record.storage_key)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Storage error: {e}"
        )

    def iter_chunks():
        try:
            for chunk in response.stream(amt=65536):
                yield chunk
        finally:
            response.close()
            response.release_conn()

    mime = file_record.mime_type or "application/octet-stream"
    # Use RFC 5987 encoding for filenames with non-ASCII / special characters
    import urllib.parse
    encoded_name = urllib.parse.quote(file_record.filename)
    return StreamingResponse(
        iter_chunks(),
        media_type=mime,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}",
            "Content-Length": str(file_record.size_bytes),
        },
    )


@router.get("/{file_id}/aps-raw-download")
def download_aps_raw_data(
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Download complete unfiltered APS API responses as JSON file
    
    - Returns raw APS metadata without truncation
    - Enforces organization-level access control
    - Downloads as file to avoid browser performance issues
    """
    if not current_user.org_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization"
        )
    
    org_id = get_current_org_id(current_user, db)
    
    # Get file service and fetch file
    file_service = FileService(db)
    file_record = file_service.get_file(file_id=file_id, org_id=org_id)
    
    if not file_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found or access denied"
        )
    
    # Extract APS raw responses from metadata
    metadata = file_record.parsed_metadata or {}
    aps_raw_responses = metadata.get("aps_raw_responses")
    
    if not aps_raw_responses or not aps_raw_responses.get("available"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="APS raw responses not available for this file"
        )
    
    # Return as downloadable JSON file
    filename = f"{file_record.filename}_aps_raw.json"
    return JSONResponse(
        content=aps_raw_responses,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Type": "application/json"
        }
    )


def _summarize_metadata_for_list(metadata: Optional[dict]) -> Optional[dict]:
    """Return metadata safe for list responses — strips bulk aps_raw_responses data."""
    if not metadata:
        return metadata
    aps_raw = metadata.get("aps_raw_responses")
    result = {k: v for k, v in metadata.items() if k != "aps_raw_responses"}
    if aps_raw:
        # Keep a lightweight summary so the UI knows raw data exists and is downloadable
        result["aps_raw_responses"] = {
            "available": aps_raw.get("available", False),
            "response_count": aps_raw.get("response_count", 0),
        }
    return result or None


@router.get("", response_model=List[FileResponse])
def list_files(
    submission_id: Optional[UUID] = None,
    limit: int = 100,
    offset: int = 0,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    List files for the user's organization
    
    - Optionally filter by submission
    - Returns paginated results
    """
    if not current_user.org_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization"
        )
    
    org_id = get_current_org_id(current_user, db)
    
    file_service = FileService(db)
    files = file_service.list_files(
        org_id=org_id,
        submission_id=submission_id,
        limit=min(limit, 100),
        offset=offset
    )
    
    return [
        FileResponse(
            id=f.id,
            filename=f.filename,
            mime_type=f.mime_type,
            size=f.size_bytes,
            storage_key=f.storage_key,
            sha256=f.sha256,
            scan_status=f.scan_status,
            uploaded_by=f.uploaded_by,
            submission_id=f.submission_id,
            status=(f.parsed_metadata or {}).get("processing_status", "pending"),  # Use processing status, not scan status
            created_at=f.created_at.isoformat(),
            # Strip bulk aps_raw_responses (~3MB per file) from list responses to avoid huge payloads.
            # A lightweight summary is kept so the UI knows raw data is downloadable.
            # Full raw data is served by the dedicated /files/{id}/aps-raw-download endpoint.
            file_metadata=_summarize_metadata_for_list(f.parsed_metadata),
            replaces_id=f.replaces_id, revision=_revision(db, f),
        )
        for f in files
    ]

@router.delete("/{file_id}", dependencies=[Depends(require("submission:update"))], status_code=status.HTTP_204_NO_CONTENT)
def delete_file(
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete a file
    
    - Soft deletes the file
    - Removes it from submission
    """
    if not current_user.org_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization"
        )
    
    org_id = get_current_org_id(current_user, db)
    
    # Get file and verify access
    file_service = FileService(db)
    file = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.org_id == org_id,
        FileModel.is_deleted == False
    ).first()
    
    if not file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found"
        )
    
    # Soft delete
    from datetime import datetime, timezone
    file.is_deleted = True
    file.deleted_at = datetime.now(timezone.utc)
    audit.record(db, "file.deleted", org_id=org_id, user=current_user, resource=("file", file.id),
                 details={"name": file.filename, "sha256": file.sha256, "submission_id": file.submission_id})
    db.commit()
    
    return None

@router.post("/{file_id}/retry", dependencies=[Depends(throttle("file-retry", 10)), Depends(require("submission:update"))])
def retry_file_processing(
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Retry processing for a stuck or failed file
    
    - Resets file status to pending and queues processing task
    - Useful for files stuck in 'processing' state due to worker crashes
    """
    if not current_user.org_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization"
        )
    
    org_id = get_current_org_id(current_user, db)
    
    file_service = FileService(db)
    file = file_service.get_file(file_id=file_id, org_id=org_id)
    
    if not file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found"
        )
    
    # Check if it's a CAD file
    if not _is_cad_file(file.mime_type, file.filename):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only CAD files can be reprocessed"
        )
    
    # Reset file metadata to pending status
    file.parsed_metadata = dict(file.parsed_metadata or {})
    file.parsed_metadata["processing_status"] = "pending"
    file.parsed_metadata["retry_requested_at"] = datetime.now(timezone.utc).isoformat()
    file.parsed_metadata.pop("processing_started_at", None)
    file.parsed_metadata.pop("processing_completed_at", None)
    file.parsed_metadata.pop("error", None)
    from sqlalchemy.orm import attributes as sa_attributes
    sa_attributes.flag_modified(file, "parsed_metadata")
    audit.record(db, "file.reprocessed", org_id=org_id, user=current_user, resource=("file", file.id),
                 details={"name": file.filename, "submission_id": file.submission_id})

    db.commit()
    
    # Queue processing task
    task = process_cad_file.delay(str(file_id))
    
    return {
        "message": "File processing queued",
        "file_id": str(file_id),
        "task_id": task.id,
        "status": "pending"
    }


def _is_cad_file(mime_type: str, filename: str) -> bool:
    """Check if file is a CAD file that needs processing"""
    cad_extensions = ['.ifc', '.dxf', '.dwg']
    cad_mime_types = ['ifc', 'dxf', 'dwg']
    
    filename_lower = filename.lower()
    mime_lower = mime_type.lower()
    
    return (
        any(filename_lower.endswith(ext) for ext in cad_extensions) or
        any(mime in mime_lower for mime in cad_mime_types)
    )
