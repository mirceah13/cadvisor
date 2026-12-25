"""
Finding review endpoints (human-in-the-loop).

Reviewers accept, reject, modify or ask for more information on findings.
Every route is scoped to the caller's organization.
"""
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core import audit
from app.core.database import get_db
from app.core.org import get_current_org_id, get_finding_for_org
from app.core.security import get_current_user
from app.core.rbac import require
from app.models import (
    AnalysisRun, FeedbackAction, Finding, FindingFeedback, FindingSeverity,
    FindingStatus, Project, Submission, User,
)
from app.services.feedback import ACTION_TO_STATUS, FeedbackService

router = APIRouter()


# Request/Response Models
class FeedbackCreate(BaseModel):
    finding_id: UUID
    action: FeedbackAction = Field(..., description="accept, reject, modify or needs_info")
    final_statement: Optional[str] = Field(None, description="Corrected statement; required for 'modify'")
    reason_code: Optional[str] = Field(None, max_length=100)
    notes: Optional[str] = None


class FeedbackResponse(BaseModel):
    id: UUID
    finding_id: UUID
    reviewer_id: UUID
    reviewer_name: str
    action: str
    final_statement: Optional[str]
    reason_code: Optional[str]
    notes: Optional[str]
    finding_status: Optional[str] = None
    created_at: str


class FindingStatusUpdate(BaseModel):
    status: FindingStatus = Field(..., description="pending, accepted, rejected, modified or needs_info")
    comment: Optional[str] = None
    final_statement: Optional[str] = Field(None, description="Required when status is 'modified'")


class BulkUpdateRequest(BaseModel):
    finding_ids: List[UUID] = Field(..., min_length=1, max_length=500)
    status: Optional[FindingStatus] = None
    severity: Optional[FindingSeverity] = None
    comment: Optional[str] = None


class ReviewStatistics(BaseModel):
    by_status: dict
    by_severity: dict
    by_action: dict
    total_findings: int
    total_feedback: int
    needs_review_count: int


def _feedback_response(fb: FindingFeedback, reviewer: Optional[User], finding: Optional[Finding] = None) -> FeedbackResponse:
    return FeedbackResponse(
        id=fb.id,
        finding_id=fb.finding_id,
        reviewer_id=fb.reviewer_id,
        reviewer_name=(reviewer.name or reviewer.email) if reviewer else "Unknown",
        action=fb.action.value,
        final_statement=fb.final_statement,
        reason_code=fb.reason_code,
        notes=fb.notes,
        finding_status=finding.status.value if finding else None,
        created_at=fb.created_at.isoformat(),
    )


def _record_review(db: Session, org_id: UUID, user: User, findings, status=None, severity=None,
                   notes=None, final_statement=None) -> None:
    """
    One audit record per finding, added before the change so it holds the old
    values. It is saved by the same commit as the review, or not at all.
    """
    for finding in findings:
        changed = audit.changes(
            {"status": finding.status.value, "severity": finding.severity.value},
            {"status": (status or finding.status).value, "severity": (severity or finding.severity).value},
        )
        details = {**audit.finding_details(finding), "changes": changed}
        if notes:
            details["comment"] = notes
        if final_statement:
            details["final_statement"] = final_statement
        if changed or notes or final_statement:
            audit.record(db, "finding.reviewed", org_id=org_id, user=user,
                         resource=("finding", finding.id), details=details)


@router.post("/feedback", dependencies=[Depends(require("finding:review"))], response_model=FeedbackResponse, status_code=201)
def submit_feedback(
    feedback: FeedbackCreate,
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """
    Review a finding. The action also sets the finding's status:
    accept -> accepted, reject -> rejected, modify -> modified, needs_info -> needs_info.
    """
    finding = get_finding_for_org(db, feedback.finding_id, org_id)
    _record_review(db, org_id, current_user, [finding], status=ACTION_TO_STATUS.get(feedback.action),
                   notes=feedback.notes, final_statement=feedback.final_statement)
    try:
        feedback_obj = FeedbackService(db).create_feedback(
            finding=finding,
            reviewer_id=current_user.id,
            action=feedback.action,
            final_statement=feedback.final_statement,
            reason_code=feedback.reason_code,
            notes=feedback.notes,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _feedback_response(feedback_obj, current_user, finding)


class CommentCreate(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)


@router.post("/findings/{finding_id}/comments", dependencies=[Depends(require("submission:update"))],
             response_model=FeedbackResponse, status_code=201)
def comment_on_finding(
    finding_id: UUID,
    body: CommentCreate,
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """
    A note on a finding. It does not change the finding's status, so the people
    who prepared the submission can answer a reviewer without reviewing.
    """
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="A comment needs some text")
    finding = get_finding_for_org(db, finding_id, org_id)
    audit.record(db, "finding.commented", org_id=org_id, user=current_user, resource=("finding", finding.id),
                 details={**audit.finding_details(finding), "comment": text})
    comment = FeedbackService(db).create_feedback(
        finding=finding, reviewer_id=current_user.id, action=FeedbackAction.COMMENT, notes=text)
    return _feedback_response(comment, current_user, finding)


@router.get("/findings/{finding_id}/feedback", response_model=List[FeedbackResponse])
def get_finding_feedback(
    finding_id: UUID,
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """All review feedback for a finding, newest first."""
    get_finding_for_org(db, finding_id, org_id)
    feedback_list = FeedbackService(db).get_feedback(finding_id)
    reviewers = {
        u.id: u for u in db.query(User).filter(
            User.id.in_({fb.reviewer_id for fb in feedback_list})
        ).all()
    } if feedback_list else {}
    return [_feedback_response(fb, reviewers.get(fb.reviewer_id)) for fb in feedback_list]


@router.get("/feedback/user", response_model=List[FeedbackResponse])
def get_user_feedback(
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """The current user's own review history in this organization."""
    feedback_list = FeedbackService(db).get_user_feedback(current_user.id, org_id, limit)
    return [_feedback_response(fb, current_user) for fb in feedback_list]


@router.put("/findings/{finding_id}/status", dependencies=[Depends(require("finding:review"))])
def update_finding_status(
    finding_id: UUID,
    update: FindingStatusUpdate,
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """Set a finding's status; anything other than 'pending' is recorded as review feedback."""
    finding = get_finding_for_org(db, finding_id, org_id)
    _record_review(db, org_id, current_user, [finding], status=update.status,
                   notes=update.comment, final_statement=update.final_statement)
    try:
        FeedbackService(db).set_finding_status(
            finding, update.status, current_user.id,
            notes=update.comment, final_statement=update.final_statement,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "id": finding.id,
        "status": finding.status.value,
        "message": f"Finding status updated to {finding.status.value}",
    }


@router.post("/findings/bulk-update", dependencies=[Depends(require("finding:review"))])
def bulk_update_findings(
    update: BulkUpdateRequest,
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """Apply one status and/or severity to several findings at once (all or nothing)."""
    if update.status is None and update.severity is None:
        raise HTTPException(status_code=400, detail="Provide a status and/or a severity")
    if update.status == FindingStatus.MODIFIED:
        raise HTTPException(status_code=400, detail="'modified' needs a per-finding final statement; update findings one at a time")

    wanted = set(update.finding_ids)
    findings = db.query(Finding).join(
        AnalysisRun, Finding.analysis_run_id == AnalysisRun.id
    ).join(
        Submission, AnalysisRun.submission_id == Submission.id
    ).join(Project).filter(
        Finding.id.in_(wanted),
        Project.org_id == org_id,
        Submission.is_deleted == False,  # noqa: E712
    ).all()
    if len(findings) != len(wanted):
        # Missing and other-organization findings look the same on purpose
        raise HTTPException(status_code=404, detail="One or more findings not found")

    _record_review(db, org_id, current_user, findings, status=update.status,
                   severity=update.severity, notes=update.comment)
    count = FeedbackService(db).bulk_update_findings(
        findings, current_user.id,
        status=update.status, severity=update.severity, notes=update.comment,
    )
    return {
        "updated_count": count,
        "finding_ids": [f.id for f in findings],
        "message": f"Successfully updated {count} findings",
    }


@router.get("/feedback/statistics", response_model=ReviewStatistics)
def get_review_statistics(
    org_id: UUID = Depends(get_current_org_id),
    db: Session = Depends(get_db)
):
    """Review statistics for the current organization."""
    return ReviewStatistics(**FeedbackService(db).get_review_statistics(org_id))
