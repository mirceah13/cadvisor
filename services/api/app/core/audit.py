"""
The audit trail: who did what, to what, when and from where.

    audit.record(db, "project.deleted", org_id=org_id, user=current_user,
                 resource=("project", project.id), details={"name": project.name})
    db.commit()

A record is added to the caller's session and saved by the caller's commit, so
an action and its record are saved together or not at all. Records are never
changed afterwards (the database refuses updates), and nothing in the API
deletes one.

Never put secrets in `details`: no passwords, tokens or file contents.
"""
from contextvars import ContextVar
from typing import Any, Dict, Optional, Tuple
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import AuditLog

# Set once per request by the middleware in app.main; empty in background jobs.
request_info: ContextVar[Dict[str, Optional[str]]] = ContextVar("audit_request_info", default={})

# What the activity screen calls each action. An action missing here still shows, by its name.
ACTIONS: Dict[str, str] = {
    "auth.registered": "Created the account and the organization",
    "auth.signed_in": "Signed in",
    "auth.sign_in_failed": "Sign-in refused: wrong password",
    "auth.locked_out": "Account locked after repeated wrong passwords",
    "auth.email_verified": "Confirmed the email address",
    "auth.password_reset_requested": "Asked for a password reset link",
    "auth.password_reset": "Set a new password from a reset link",
    "auth.password_changed": "Changed the password",
    "auth.switched_organization": "Switched to this organization",
    "member.invited": "Invited a person",
    "member.invitation_cancelled": "Cancelled an invitation",
    "member.joined": "Accepted an invitation",
    "member.role_changed": "Changed a member's role",
    "member.suspended": "Suspended a member",
    "member.restored": "Restored a member",
    "member.removed": "Removed a member",
    "org.language_changed": "Changed the language of findings and reports",
    "plan.changed": "Changed the plan",
    "plan.cancelled": "Cancelled the plan",
    "billing.checkout_started": "Started a payment for a plan",
    "billing.payment_failed": "A payment failed",
    "billing.payment_recovered": "A failed payment was made good",
    "auth.session_ended": "Signed out of other devices",
    "account.deleted": "Deleted their account",
    "org.deletion_scheduled": "Deleted the organization",
    "org.restored": "Restored the organization",
    "org.ownership_transferred": "Handed over ownership",
    "org.exported": "Exported the organization's data",
    "org.retention_changed": "Changed how long deleted items are kept",
    "project.created": "Created a project",
    "project.updated": "Edited a project",
    "project.deleted": "Deleted a project",
    "submission.created": "Created a submission",
    "submission.updated": "Edited a submission",
    "submission.deleted": "Deleted a submission",
    "file.uploaded": "Uploaded a file",
    "file.deleted": "Removed a file",
    "file.replaced": "Replaced a file with a revision",
    "file.reprocessed": "Read a drawing again",
    "file.purged": "Removed a deleted file from storage for good",
    "analysis.started": "Started an analysis",
    "analysis.completed": "Analysis finished",
    "analysis.failed": "Analysis failed",
    "analysis.run_deleted": "Deleted an analysis run",
    "finding.reviewed": "Reviewed a finding",
    "finding.commented": "Commented on a finding",
    "submission.reviewer_assigned": "Assigned a reviewer",
    "review.completed": "Completed a review",
    "review.reopened": "Reopened a review",
    "report.generated": "Generated a report",
    "regulation.added": "Added a regulation",
    "regulation.deleted": "Deleted a regulation",
    "regulation.reingested": "Read a regulation again",
}


def changes(before: Dict[str, Any], after: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """The fields that differ, as {"field": {"from": old, "to": new}}."""
    out = {}
    for key in sorted(set(before) | set(after)):
        if before.get(key) != after.get(key):
            out[key] = {"from": before.get(key), "to": after.get(key)}
    return out


def record(
    db: Session,
    action: str,
    *,
    org_id: Optional[Any] = None,
    user: Optional[Any] = None,
    actor_email: Optional[str] = None,
    resource: Optional[Tuple[str, Any]] = None,
    details: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    """Add one audit record to the session. The caller commits."""
    info = request_info.get() or {}
    resource_type, resource_id = resource or (None, None)
    entry = AuditLog(
        org_id=UUID(str(org_id)) if org_id else None,
        user_id=getattr(user, "id", None),
        actor_email=(actor_email or getattr(user, "email", None) or None),
        action=action,
        resource_type=resource_type,
        resource_id=UUID(str(resource_id)) if resource_id else None,
        ip_address=info.get("ip"),
        user_agent=(info.get("user_agent") or None),
        details=_plain(details or {}),
    )
    db.add(entry)
    return entry


def finding_details(finding: Any) -> Dict[str, Any]:
    """What identifies a finding in a record, readable without the finding itself."""
    evidence = finding.evidence or {}
    run = finding.analysis_run
    return {
        "title": evidence.get("title") or (finding.statement or "")[:120],
        "severity": getattr(finding.severity, "value", finding.severity),
        "rule": (evidence.get("rule") or {}).get("id"),
        "analysis_run_id": finding.analysis_run_id,
        "submission_id": run.submission_id if run else None,
    }


def _plain(value: Any) -> Any:
    """JSON-safe copy: ids and enums as text."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_plain(v) for v in value]
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(getattr(value, "value", value))
