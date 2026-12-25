"""
Feedback Service
Human-in-the-loop review of analysis findings.

A reviewer takes one action on a finding (accept, reject, modify, needs_info);
each action is stored as a FindingFeedback row (the audit trail) and moves the
finding to the matching status. Callers are responsible for checking that the
finding belongs to the reviewer's organization (see app.core.org).
"""

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    AnalysisRun, FeedbackAction, Finding, FindingFeedback, FindingSeverity,
    FindingStatus, Project, Submission,
)

logger = logging.getLogger(__name__)

ACTION_TO_STATUS = {
    FeedbackAction.ACCEPT: FindingStatus.ACCEPTED,
    FeedbackAction.REJECT: FindingStatus.REJECTED,
    FeedbackAction.MODIFY: FindingStatus.MODIFIED,
    FeedbackAction.NEEDS_INFO: FindingStatus.NEEDS_INFO,
}
STATUS_TO_ACTION = {status: action for action, status in ACTION_TO_STATUS.items()}

# Findings a reviewer still has to look at
OPEN_STATUSES = (FindingStatus.PENDING, FindingStatus.NEEDS_INFO)


class FeedbackService:
    """Service for managing finding feedback and reviews"""

    def __init__(self, db: Session):
        self.db = db

    def create_feedback(
        self,
        finding: Finding,
        reviewer_id: UUID,
        action: FeedbackAction,
        final_statement: Optional[str] = None,
        reason_code: Optional[str] = None,
        notes: Optional[str] = None,
        commit: bool = True,
    ) -> FindingFeedback:
        """Record a review action and move the finding to the matching status."""
        if action == FeedbackAction.MODIFY and not (final_statement or "").strip():
            raise ValueError("final_statement is required when modifying a finding")
        if action == FeedbackAction.COMMENT and not (notes or "").strip():
            raise ValueError("A comment needs some text")

        feedback = FindingFeedback(
            finding_id=finding.id,
            reviewer_id=reviewer_id,
            action=action,
            final_statement=final_statement,
            reason_code=reason_code,
            notes=notes,
        )
        self.db.add(feedback)
        finding.status = ACTION_TO_STATUS.get(action, finding.status)   # a comment changes nothing

        if commit:
            self.db.commit()
            self.db.refresh(feedback)
        logger.info(f"Feedback {action.value} on finding {finding.id} by user {reviewer_id}")
        return feedback

    def get_feedback(self, finding_id: UUID) -> List[FindingFeedback]:
        """All feedback for a finding, newest first"""
        return self.db.query(FindingFeedback).filter(
            FindingFeedback.finding_id == finding_id
        ).order_by(FindingFeedback.created_at.desc()).all()

    def get_user_feedback(self, reviewer_id: UUID, org_id: UUID, limit: int = 50) -> List[FindingFeedback]:
        """A reviewer's own feedback within one organization, newest first"""
        return self._org_scoped(self.db.query(FindingFeedback).join(
            Finding, FindingFeedback.finding_id == Finding.id
        ), org_id).filter(
            FindingFeedback.reviewer_id == reviewer_id
        ).order_by(FindingFeedback.created_at.desc()).limit(limit).all()

    def set_finding_status(
        self,
        finding: Finding,
        status: FindingStatus,
        reviewer_id: UUID,
        notes: Optional[str] = None,
        final_statement: Optional[str] = None,
        commit: bool = True,
    ) -> Finding:
        """
        Set a finding's status. Every status except "pending" is a review action
        and is recorded as feedback; "pending" just reopens the finding.
        """
        if status == FindingStatus.PENDING:
            finding.status = FindingStatus.PENDING
            if commit:
                self.db.commit()
        else:
            self.create_feedback(
                finding, reviewer_id, STATUS_TO_ACTION[status],
                final_statement=final_statement, notes=notes, commit=commit,
            )
        return finding

    def bulk_update_findings(
        self,
        findings: List[Finding],
        reviewer_id: UUID,
        status: Optional[FindingStatus] = None,
        severity: Optional[FindingSeverity] = None,
        notes: Optional[str] = None,
    ) -> int:
        """Apply the same status and/or severity to several findings in one transaction."""
        for finding in findings:
            if severity is not None:
                finding.severity = severity
            if status is not None:
                self.set_finding_status(finding, status, reviewer_id, notes=notes, commit=False)
        self.db.commit()
        logger.info(f"Bulk updated {len(findings)} findings")
        return len(findings)

    def _org_scoped(self, query, org_id: UUID):
        """Join a Finding-based query through run -> submission -> project to one organization."""
        return query.join(
            AnalysisRun, Finding.analysis_run_id == AnalysisRun.id
        ).join(
            Submission, AnalysisRun.submission_id == Submission.id
        ).join(
            Project, Submission.project_id == Project.id
        ).filter(Project.org_id == org_id, Submission.is_deleted == False)  # noqa: E712

    def get_findings_needing_review(self, org_id: UUID, limit: int = 50) -> List[Finding]:
        """Findings still waiting for a reviewer, most severe first"""
        return self._org_scoped(self.db.query(Finding), org_id).filter(
            Finding.status.in_(OPEN_STATUSES)
        ).order_by(Finding.severity.desc(), Finding.created_at.desc()).limit(limit).all()

    def get_review_statistics(self, org_id: UUID) -> Dict[str, Any]:
        """Counts of findings by status and severity, and of feedback by action."""
        status_counts = self._org_scoped(
            self.db.query(Finding.status, func.count(Finding.id)), org_id
        ).group_by(Finding.status).all()

        severity_counts = self._org_scoped(
            self.db.query(Finding.severity, func.count(Finding.id)), org_id
        ).group_by(Finding.severity).all()

        action_counts = self._org_scoped(
            self.db.query(FindingFeedback.action, func.count(FindingFeedback.id)).join(
                Finding, FindingFeedback.finding_id == Finding.id
            ), org_id
        ).group_by(FindingFeedback.action).all()

        by_status = {status.value: count for status, count in status_counts}
        return {
            "by_status": by_status,
            "by_severity": {severity.value: count for severity, count in severity_counts},
            "by_action": {action.value: count for action, count in action_counts},
            "total_findings": sum(by_status.values()),
            "total_feedback": sum(count for _, count in action_counts),
            "needs_review_count": sum(by_status.get(s.value, 0) for s in OPEN_STATUSES),
        }
