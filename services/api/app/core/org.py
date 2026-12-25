"""
Organization resolution shared by endpoints.

Submissions and findings have no org column of their own: they are scoped
through Project.org_id, so the helpers here do that join in one place.
"""
from typing import Optional
from uuid import UUID

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models import (
    AnalysisRun, Finding, Organization, OrgMember, OrgMemberStatus, Project, Submission, User,
)


def get_current_membership(
    current_user: User, db: Session, preferred_org_id=None
) -> Optional[OrgMember]:
    """
    The membership every endpoint acts under.

    A user can belong to several organizations. The access token names the one
    it was issued for (login picks the oldest; /auth/switch-organization picks
    another), and that one is used while the membership there is still ACTIVE.
    Otherwise it falls back to the oldest ACTIVE membership. Invited and
    suspended memberships never grant access, and neither does a membership
    of an organization that was deleted. Returns None if there is none.
    """
    active = db.query(OrgMember).join(Organization, Organization.id == OrgMember.org_id).filter(
        OrgMember.user_id == current_user.id,
        OrgMember.status == OrgMemberStatus.ACTIVE,
        Organization.is_deleted == False,  # noqa: E712
    )
    preferred = preferred_org_id or getattr(current_user, "token_org_id", None)
    if preferred:
        try:
            membership = active.filter(OrgMember.org_id == UUID(str(preferred))).first()
        except ValueError:
            membership = None
        if membership:
            return membership
    return active.order_by(OrgMember.created_at.asc(), OrgMember.id.asc()).first()


def get_current_org_id(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UUID:
    """The caller's organization (see get_current_membership); 403 if they have none."""
    membership = get_current_membership(current_user, db)
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User must belong to an organization",
        )
    return membership.org_id


def get_submission_for_org(db: Session, submission_id: UUID, org_id: UUID) -> Submission:
    """The submission, or 404 if it is missing, deleted or in another organization."""
    submission = db.query(Submission).join(Project).filter(
        Submission.id == submission_id,
        Submission.is_deleted == False,  # noqa: E712
        Project.org_id == org_id,
    ).first()
    if not submission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")
    return submission


def get_run_for_org(db: Session, analysis_run_id: UUID, org_id: UUID) -> AnalysisRun:
    """The analysis run, or 404 if it is missing, of a deleted submission or in another organization."""
    run = db.query(AnalysisRun).join(
        Submission, AnalysisRun.submission_id == Submission.id
    ).join(Project).filter(
        AnalysisRun.id == analysis_run_id,
        Project.org_id == org_id,
        Submission.is_deleted == False,  # noqa: E712
    ).first()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis run not found")
    return run


def get_finding_for_org(db: Session, finding_id: UUID, org_id: UUID) -> Finding:
    """The finding, or 404 if it is missing, of a deleted submission or in another organization."""
    finding = db.query(Finding).join(
        AnalysisRun, Finding.analysis_run_id == AnalysisRun.id
    ).join(
        Submission, AnalysisRun.submission_id == Submission.id
    ).join(Project).filter(
        Finding.id == finding_id,
        Project.org_id == org_id,
        Submission.is_deleted == False,  # noqa: E712
    ).first()
    if not finding:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Finding not found")
    return finding
