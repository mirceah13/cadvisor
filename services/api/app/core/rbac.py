"""
RBAC (role-based access control) and plan limits.

Use as a route dependency:

    @router.post("", dependencies=[Depends(require("project:create", limit="projects"))])

The role comes from the caller's active membership (app.core.org), the same one
every endpoint uses to pick the organization, so the permission is always
checked against the organization the request will act on.
"""
from typing import Optional
from uuid import UUID

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.org import get_current_membership
from app.core.security import get_current_user
from app.models import User, UserRole

_CONTRIBUTOR = {
    "project:create",
    "submission:create",
    "submission:update",   # includes uploading, retrying and removing its files
    "submission:analyze",
}
_REVIEWER = _CONTRIBUTOR | {
    "project:update",
    "finding:review",
}
_ADMIN = _REVIEWER | {
    "org:update",
    "org:invite",
    "org:audit",           # read the audit trail of the whole organization
    "org:export",          # download everything the organization holds
    "project:delete",
    "submission:delete",   # includes deleting analysis runs
    "kb:create",
    "kb:update",
    "kb:delete",
    "ruleset:create",
    "ruleset:update",
}
_OWNER = _ADMIN | {
    "org:delete",
    "org:remove_member",
    "org:manage_billing",
    "ruleset:activate",
}

# Permission matrix. Viewers can read everything in their organization and change nothing.
PERMISSIONS = {
    UserRole.OWNER: _OWNER,
    UserRole.ADMIN: _ADMIN,
    UserRole.REVIEWER: _REVIEWER,
    UserRole.CONTRIBUTOR: _CONTRIBUTOR,
    UserRole.VIEWER: set(),
}


def has_permission(role: UserRole, permission: str) -> bool:
    """Check if a role has a specific permission"""
    return permission in PERMISSIONS.get(role, set())


def limit_exceeded(detail: str, limit_type: str) -> HTTPException:
    """402: the organization's plan does not allow this (expired trial or a limit reached)."""
    return HTTPException(
        status_code=status.HTTP_402_PAYMENT_REQUIRED,
        detail=detail,
        headers={"X-Limit-Type": limit_type},
    )


def enforce_limit(db: Session, org_id: UUID, limit_type: str, amount: int = 1) -> None:
    """Raise 402 unless the organization's plan allows `amount` more of `limit_type`."""
    from app.services.subscription import SubscriptionService
    allowed, message = SubscriptionService(db).check_limit(org_id, limit_type, amount)
    if not allowed:
        raise limit_exceeded(message, limit_type)


def enforce_upload_limits(db: Session, org_id: UUID, size_bytes: int) -> None:
    """Raise 402 if a file of this size breaks the plan's per-file or total storage limit."""
    from app.services.subscription import SubscriptionService
    service = SubscriptionService(db)
    allowed, message = service.check_file_size_limit(org_id, size_bytes)
    if not allowed:
        raise limit_exceeded(message, "file_size_mb")
    allowed, message = service.check_storage_limit(org_id, size_bytes)
    if not allowed:
        raise limit_exceeded(message, "storage_gb")


def require(permission: Optional[str] = None, limit: Optional[str] = None):
    """
    Route dependency: the caller must hold `permission` in their organization
    and, if `limit` is given, the organization's plan must allow one more of it.
    Returns the caller's organization id.
    """
    def checker(
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> UUID:
        membership = get_current_membership(current_user, db)
        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User must belong to an organization",
            )
        if permission and not has_permission(membership.role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Your role ({membership.role.value}) does not allow this action",
            )
        if limit:
            enforce_limit(db, membership.org_id, limit)
        return membership.org_id

    return checker
