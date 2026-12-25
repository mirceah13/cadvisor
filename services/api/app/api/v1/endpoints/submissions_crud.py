"""
Submissions CRUD endpoints
"""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from typing import List, Optional
from uuid import UUID
from datetime import datetime, timezone
from pydantic import BaseModel, Field

from app.core import audit
from app.core.database import get_db
from app.models import Submission, User, OrgMember, Project
from app.core.security import get_current_user
from app.core.rbac import has_permission, require
from app.core.org import get_current_org_id, get_current_membership, get_submission_for_org

router = APIRouter()


# Request/Response Models
class SubmissionCreate(BaseModel):
    name: str = Field(..., max_length=255)
    description: Optional[str] = None
    project_id: UUID  # Required - submissions must belong to a project


class DeclaredDetails(BaseModel):
    """
    What the submitter states about the building. Regulations size exits by
    the number of people, which no plan shows. Every field is optional:
    an unanswered question stays unknown, it is never assumed.
    """
    building_use: Optional[str] = Field(None, max_length=120)
    occupants_floor: Optional[int] = Field(None, ge=0, le=100000)
    occupants_building: Optional[int] = Field(None, ge=0, le=1000000)
    exits_floor: Optional[int] = Field(None, ge=0, le=100)
    escape_stairs: Optional[int] = Field(None, ge=0, le=50)
    escape_doors: Optional[str] = Field(None, max_length=300)   # door tags, comma separated
    building_height_m: Optional[float] = Field(None, ge=0, le=1000)
    sprinklers: Optional[bool] = None

    class Config:
        extra = "forbid"


class SubmissionUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    declared: Optional[DeclaredDetails] = None


class FindingsSummary(BaseModel):
    total: int = 0
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0


class SubmissionResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str]
    status: str
    project_id: UUID
    project_name: Optional[str] = None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    files_count: int = 0
    findings_summary: Optional[FindingsSummary] = None
    profile: Optional[dict] = None
    declared: Optional[dict] = None
    reviewer_id: Optional[UUID] = None
    reviewer_name: Optional[str] = None
    # The outcome of the latest completed review and what the submitter has to do next (app.services.revision)
    review: Optional[dict] = None
    
    class Config:
        from_attributes = True


def _reviewer(db: Session, submission: Submission) -> dict:
    """Who is asked to review this submission, for a response."""
    from app.services import revision
    state = {"review": revision.submission_state(db, submission)}
    if not submission.reviewer_id:
        return state
    person = db.query(User).filter(User.id == submission.reviewer_id).first()
    return {**state, "reviewer_id": submission.reviewer_id,
            "reviewer_name": (person.name or person.email) if person else None}


# Endpoints
@router.post("", dependencies=[Depends(require("submission:create", limit="submissions_per_month"))], response_model=SubmissionResponse, status_code=status.HTTP_201_CREATED)
async def create_submission(
    submission_data: SubmissionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new submission"""
    # Verify the project belongs to the user's organisation (not just created_by)
    org_member = get_current_membership(current_user, db)
    if not org_member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active organization membership"
        )
    project = db.query(Project).filter(
        Project.id == submission_data.project_id,
        Project.org_id == org_member.org_id,
        Project.is_deleted == False,  # noqa: E712
    ).first()
    
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found or you don't have access"
        )
    
    # Create submission
    submission = Submission(
        name=submission_data.name,
        description=submission_data.description,
        project_id=submission_data.project_id,
        created_by=current_user.id,
        status="draft"
    )
    
    db.add(submission)
    db.flush()
    audit.record(db, "submission.created", org_id=org_member.org_id, user=current_user,
                 resource=("submission", submission.id),
                 details={"name": submission.name, "project": project.name, "project_id": project.id})
    db.commit()
    db.refresh(submission)
    
    # Get files count
    from app.models import File
    files_count = db.query(func.count(File.id)).filter(
        File.submission_id == submission.id,
        File.is_deleted == False
    ).scalar() or 0
    
    # Get project name
    project_name = project.name
    
    response = SubmissionResponse(
        id=submission.id,
        name=submission.name,
        description=submission.description,
        status=submission.status,
        project_id=submission.project_id,
        project_name=project_name,
        created_by=submission.created_by,
        created_at=submission.created_at,
        updated_at=submission.updated_at,
        files_count=files_count,
        findings_summary=None,  # New submission has no findings yet
        profile=submission.profile,
            declared=submission.declared,
            **_reviewer(db, submission)
    )
    
    return response


@router.get("", response_model=List[SubmissionResponse])
async def list_submissions(
    project_id: Optional[UUID] = None,
    status: Optional[str] = None,
    assigned_to_me: bool = False,
    skip: int = 0,
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List submissions for the user"""
    limit = min(limit, 100)  # cap at 100
    # Get user's org and all its projects
    org_member = get_current_membership(current_user, db)
    if not org_member:
        return []
    user_projects = db.query(Project).filter(
        Project.org_id == org_member.org_id
    ).all()
    
    project_ids = [p.id for p in user_projects]
    
    if not project_ids:
        return []
    
    # Build query
    query = db.query(Submission).filter(
        Submission.project_id.in_(project_ids),
        Submission.is_deleted == False
    )
    
    if project_id:
        query = query.filter(Submission.project_id == project_id)
    
    if status:
        query = query.filter(Submission.status == status)

    if assigned_to_me:
        query = query.filter(Submission.reviewer_id == current_user.id)
    
    submissions = query.order_by(desc(Submission.created_at)).offset(skip).limit(limit).all()
    
    # Enhance with files count and project names
    from app.models import File, Finding, AnalysisRun, FindingSeverity
    response_list = []
    
    for submission in submissions:
        files_count = db.query(func.count(File.id)).filter(
            File.submission_id == submission.id,
            File.is_deleted == False
        ).scalar() or 0
        
        project_name = None
        if submission.project_id:
            project = db.query(Project).filter(Project.id == submission.project_id).first()
            project_name = project.name if project else None
        
        # Get findings summary
        findings_summary = None
        analysis_runs = db.query(AnalysisRun).filter(
            AnalysisRun.submission_id == submission.id
        ).all()
        
        if analysis_runs:
            run_ids = [run.id for run in analysis_runs]
            total_findings = db.query(func.count(Finding.id)).filter(
                Finding.analysis_run_id.in_(run_ids)
            ).scalar() or 0
            
            critical = db.query(func.count(Finding.id)).filter(
                Finding.analysis_run_id.in_(run_ids),
                Finding.severity == FindingSeverity.CRITICAL
            ).scalar() or 0
            
            high = db.query(func.count(Finding.id)).filter(
                Finding.analysis_run_id.in_(run_ids),
                Finding.severity == FindingSeverity.HIGH
            ).scalar() or 0
            
            medium = db.query(func.count(Finding.id)).filter(
                Finding.analysis_run_id.in_(run_ids),
                Finding.severity == FindingSeverity.MEDIUM
            ).scalar() or 0
            
            low = db.query(func.count(Finding.id)).filter(
                Finding.analysis_run_id.in_(run_ids),
                Finding.severity == FindingSeverity.LOW
            ).scalar() or 0
            
            findings_summary = FindingsSummary(
                total=total_findings,
                critical=critical,
                high=high,
                medium=medium,
                low=low
            )
        
        response_list.append(SubmissionResponse(
            id=submission.id,
            name=submission.name,
            description=submission.description,
            status=submission.status,
            project_id=submission.project_id,
            project_name=project_name,
            created_by=submission.created_by,
            created_at=submission.created_at,
            updated_at=submission.updated_at,
            files_count=files_count,
            findings_summary=findings_summary,
            profile=submission.profile,
            declared=submission.declared,
            **_reviewer(db, submission)
        ))
    
    return response_list


@router.get("/{submission_id}", response_model=SubmissionResponse)
async def get_submission(
    submission_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a specific submission (only within the caller's organizations)"""
    org_id = get_current_org_id(current_user, db)
    submission = db.query(Submission).join(Project).filter(
        Submission.id == submission_id,
        Submission.is_deleted == False,
        Project.org_id == org_id
    ).first()
    
    if not submission:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Submission not found"
        )
    
    # Get files count
    from app.models import File, Finding, AnalysisRun, FindingSeverity
    files_count = db.query(func.count(File.id)).filter(
        File.submission_id == submission.id,
        File.is_deleted == False
    ).scalar() or 0
    
    # Get project name
    project_name = None
    if submission.project_id:
        project = db.query(Project).filter(Project.id == submission.project_id).first()
        project_name = project.name if project else None
    
    # Get findings summary
    findings_summary = None
    analysis_runs = db.query(AnalysisRun).filter(
        AnalysisRun.submission_id == submission.id
    ).all()
    
    if analysis_runs:
        run_ids = [run.id for run in analysis_runs]
        total_findings = db.query(func.count(Finding.id)).filter(
            Finding.analysis_run_id.in_(run_ids)
        ).scalar() or 0
        
        critical = db.query(func.count(Finding.id)).filter(
            Finding.analysis_run_id.in_(run_ids),
            Finding.severity == FindingSeverity.CRITICAL
        ).scalar() or 0
        
        high = db.query(func.count(Finding.id)).filter(
            Finding.analysis_run_id.in_(run_ids),
            Finding.severity == FindingSeverity.HIGH
        ).scalar() or 0
        
        medium = db.query(func.count(Finding.id)).filter(
            Finding.analysis_run_id.in_(run_ids),
            Finding.severity == FindingSeverity.MEDIUM
        ).scalar() or 0
        
        low = db.query(func.count(Finding.id)).filter(
            Finding.analysis_run_id.in_(run_ids),
            Finding.severity == FindingSeverity.LOW
        ).scalar() or 0
        
        findings_summary = FindingsSummary(
            total=total_findings,
            critical=critical,
            high=high,
            medium=medium,
            low=low
        )
    
    return SubmissionResponse(
        id=submission.id,
        name=submission.name,
        description=submission.description,
        status=submission.status,
        project_id=submission.project_id,
        project_name=project_name,
        created_by=submission.created_by,
        created_at=submission.created_at,
        updated_at=submission.updated_at,
        files_count=files_count,
        findings_summary=findings_summary,
        profile=submission.profile,
            declared=submission.declared,
            **_reviewer(db, submission)
    )


@router.put("/{submission_id}", dependencies=[Depends(require("submission:update"))], response_model=SubmissionResponse)
async def update_submission(
    submission_id: UUID,
    submission_data: SubmissionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update a submission. Anyone in the organization whose role allows it, not only its creator."""
    org_id = get_current_org_id(current_user, db)
    submission = get_submission_for_org(db, submission_id, org_id)

    def state():
        return {"name": submission.name, "description": submission.description,
                "status": getattr(submission.status, "value", submission.status),
                "declared": submission.declared or {}}

    before = state()

    # Update fields
    if submission_data.name is not None:
        submission.name = submission_data.name
    if submission_data.description is not None:
        submission.description = submission_data.description
    if submission_data.status is not None:
        submission.status = submission_data.status
    if submission_data.declared is not None:
        # Stored without the unanswered questions; an empty form clears it
        answers = {k: v for k, v in submission_data.declared.model_dump().items() if v not in (None, "")}
        submission.declared = answers or None

    after = state()
    changed = audit.changes({k: v for k, v in before.items() if k != "declared"},
                            {k: v for k, v in after.items() if k != "declared"})
    # Field by field: these answers drive the checks
    for field, change in audit.changes(before["declared"], after["declared"]).items():
        changed[f"declared.{field}"] = change
    if changed:
        audit.record(db, "submission.updated", org_id=org_id, user=current_user,
                     resource=("submission", submission.id),
                     details={"name": submission.name, "changes": changed})
    db.commit()
    db.refresh(submission)
    
    # Get files count and project name
    from app.models import File
    files_count = db.query(func.count(File.id)).filter(
        File.submission_id == submission.id,
        File.is_deleted == False
    ).scalar() or 0
    
    project_name = None
    if submission.project_id:
        project = db.query(Project).filter(Project.id == submission.project_id).first()
        project_name = project.name if project else None
    
    return SubmissionResponse(
        id=submission.id,
        name=submission.name,
        description=submission.description,
        status=submission.status,
        project_id=submission.project_id,
        project_name=project_name,
        created_by=submission.created_by,
        created_at=submission.created_at,
        updated_at=submission.updated_at,
        files_count=files_count,
        profile=submission.profile,
        declared=submission.declared,
    )


class ReviewerAssignment(BaseModel):
    reviewer_id: Optional[UUID] = Field(None, description="A member who may review findings; null to unassign")


@router.put("/{submission_id}/reviewer", dependencies=[Depends(require("finding:review"))])
def assign_reviewer(
    submission_id: UUID,
    body: ReviewerAssignment,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """Ask a member to review this submission's findings. They are told by email."""
    from app.models import OrgMemberStatus
    from app.services.notifications import reviewer_assigned

    submission = get_submission_for_org(db, submission_id, org_id)
    person = None
    if body.reviewer_id:
        row = db.query(OrgMember, User).join(User, User.id == OrgMember.user_id).filter(
            OrgMember.org_id == org_id, OrgMember.user_id == body.reviewer_id,
            OrgMember.status == OrgMemberStatus.ACTIVE).first()
        if not row or not has_permission(row[0].role, "finding:review"):
            raise HTTPException(status_code=400, detail="Choose an active member who may review findings")
        person = row[1]
    if submission.reviewer_id != body.reviewer_id:
        audit.record(db, "submission.reviewer_assigned", org_id=org_id, user=current_user,
                     resource=("submission", submission.id),
                     details={"submission": submission.name,
                              "reviewer": (person.name or person.email) if person else None})
        submission.reviewer_id = body.reviewer_id
        db.commit()
        if person and person.id != current_user.id:
            background_tasks.add_task(reviewer_assigned, str(submission.id), current_user.name or current_user.email)
    return {"reviewer_id": submission.reviewer_id,
            "reviewer_name": (person.name or person.email) if person else None}


@router.delete("/{submission_id}", dependencies=[Depends(require("submission:delete"))], status_code=status.HTTP_204_NO_CONTENT)
async def delete_submission(
    submission_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete a submission. It disappears from the product, but the record, its
    files, runs, findings and reviews are kept: a compliance decision must stay
    explainable after someone tidies up.
    """
    org_id = get_current_org_id(current_user, db)
    submission = get_submission_for_org(db, submission_id, org_id)

    kept_files = [f for f in submission.files if not f.is_deleted]
    submission.is_deleted = True
    submission.deleted_at = datetime.now(timezone.utc)
    for file in kept_files:              # its files leave the lists and the storage count with it
        file.is_deleted = True
        file.deleted_at = submission.deleted_at
    audit.record(db, "submission.deleted", org_id=org_id, user=current_user,
                 resource=("submission", submission.id),
                 details={"name": submission.name, "files": len(kept_files),
                          "analysis_runs": len(submission.analysis_runs)})
    db.commit()
    
    return None


@router.get("/{submission_id}/processing-status")
def get_processing_status(
    submission_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get processing status for all files in submission
    
    - Shows which files have been parsed
    - Returns any processing errors
    """
    if not current_user.org_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization"
        )
    
    org_id = get_current_org_id(current_user, db)
    
    # Verify submission access
    submission = db.query(Submission).filter(
        Submission.id == submission_id
    ).join(Project).filter(
        Project.org_id == org_id,
        Submission.is_deleted == False,  # noqa: E712
    ).first()
    
    if not submission:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Submission not found"
        )
    
    # Get file processing status
    from app.models import File
    files = db.query(File).filter(
        File.submission_id == submission_id,
        File.deleted_at.is_(None)
    ).all()
    
    file_statuses = []
    for file in files:
        # Processing status is stored in parsed_metadata
        parsed_metadata = file.parsed_metadata or {}
        file_statuses.append({
            "file_id": str(file.id),
            "filename": file.filename,
            "mime_type": file.mime_type,
            "processing_status": parsed_metadata.get("processing_status", "pending"),
            "processing_started_at": parsed_metadata.get("processing_started_at"),
            "processing_completed_at": parsed_metadata.get("processing_completed_at"),
            "task_id": parsed_metadata.get("processing_task_id"),
            "error": parsed_metadata.get("processing_error"),  # Fixed typo
        })
    
    # Overall submission status
    total = len(files)
    completed = sum(1 for f in file_statuses if f["processing_status"] == "completed")
    failed = sum(1 for f in file_statuses if f["processing_status"] == "failed")
    processing = sum(1 for f in file_statuses if f["processing_status"] == "processing")
    
    return {
        "submission_id": str(submission_id),
        "overall_status": {
            "total_files": total,
            "completed": completed,
            "failed": failed,
            "processing": processing,
            "pending": total - completed - failed - processing
        },
        "files": file_statuses
    }
