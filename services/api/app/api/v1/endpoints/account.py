"""
Account lifecycle endpoints: a person's sessions and notification choices,
deleting an account, deleting and restoring an organization, handing over
ownership, and exporting an organization's data.

Mounted in two places: `auth_router` under /auth, `org_router` under /organizations.
See docs/account-lifecycle.md.
"""
import logging
import os
import tempfile
from datetime import datetime, timezone
from typing import Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from app.api.v1.endpoints.auth import (
    _check_lockout, _clear_failed_attempts, _language_of, _record_failed_attempt, limiter,
)
from app.core import audit, i18n
from app.core.config import settings
from app.core.database import get_db
from app.core.email import send_account_deleted_email, send_organization_deleted_email
from app.core.hardening import throttle
from app.core.i18n import tr
from app.core.org import get_current_membership
from app.core.rbac import require
from app.core.security import get_current_user, verify_password
from app.models import Organization, OrgMember, OrgMemberStatus, Subscription, User, UserRole, UserSession
from app.services import account
from app.services.storage import StorageService

auth_router = APIRouter()
org_router = APIRouter()
logger = logging.getLogger(__name__)


def _confirm_password(user: User, password: str) -> None:
    """Destructive account actions ask for the password again: a signed-in browser left open is not enough."""
    if not verify_password(password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=tr("The password is not correct."))


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------
class SessionResponse(BaseModel):
    id: UUID
    started_at: str
    last_seen_at: str
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    current: bool = False


@auth_router.get("/sessions", response_model=List[SessionResponse])
def list_sessions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Where the caller is signed in: one entry per sign-in that can still be used, this one first."""
    here = getattr(current_user, "token_session_id", None)
    sessions = account.live_sessions(db, current_user.id)
    sessions.sort(key=lambda s: str(s.id) != str(here))
    return [SessionResponse(
        id=s.id, started_at=s.created_at.isoformat(), last_seen_at=s.last_seen_at.isoformat(),
        ip_address=s.ip_address, user_agent=s.user_agent, current=str(s.id) == str(here),
    ) for s in sessions]


@auth_router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def end_session(session_id: UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Sign one of the caller's own sessions out. Its tokens stop working at once."""
    session = db.query(UserSession).filter(
        UserSession.id == session_id, UserSession.user_id == current_user.id, UserSession.revoked_at.is_(None),
    ).first()
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    account.end_session(db, session)
    membership = get_current_membership(current_user, db)
    audit.record(db, "auth.session_ended", org_id=membership.org_id if membership else None, user=current_user,
                 details={"sessions": 1})
    db.commit()


@auth_router.post("/sessions/end-others")
def end_other_sessions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Sign the caller out everywhere except here."""
    ended = account.end_sessions(db, current_user.id, keep=getattr(current_user, "token_session_id", None))
    if ended:
        membership = get_current_membership(current_user, db)
        audit.record(db, "auth.session_ended", org_id=membership.org_id if membership else None, user=current_user,
                     details={"sessions": ended})
    db.commit()
    return {"ended": ended}


# ---------------------------------------------------------------------------
# Notification choices
# ---------------------------------------------------------------------------
class NotificationChoices(BaseModel):
    reviewer_assigned: Optional[bool] = None
    analysis_finished: Optional[bool] = None
    finding_discussed: Optional[bool] = None
    review_completed: Optional[bool] = None


@auth_router.get("/me/notifications")
def get_notifications(current_user: User = Depends(get_current_user)) -> Dict[str, bool]:
    """Which notification emails the caller receives. Account and payment emails are always sent."""
    return account.notification_choices(current_user)


@auth_router.put("/me/notifications")
def set_notifications(
    body: NotificationChoices,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, bool]:
    chosen = dict(current_user.notifications or {})
    chosen.update({kind: value for kind, value in body.model_dump().items() if value is not None})
    current_user.notifications = chosen
    db.commit()
    return account.notification_choices(current_user)


# ---------------------------------------------------------------------------
# Deleting the caller's account
# ---------------------------------------------------------------------------
class PasswordConfirmation(BaseModel):
    password: str


@auth_router.post("/me/delete")
def delete_my_account(
    body: PasswordConfirmation,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Delete the caller's account. Their name, address and password are removed
    and they are signed out everywhere; what they did stays in the records of
    their organizations, without their name. Refused (409) while they are the
    only owner of an organization that has other members.
    """
    _confirm_password(current_user, body.password)
    language = _language_of(current_user, db)
    try:
        result = account.delete_account(db, current_user)
    except account.OnlyOwner as blocked:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=tr("You are the only owner of {organizations}. Make someone else an owner, or delete the "
                      "organization, before deleting your account.", organizations=", ".join(blocked.organizations)),
        )
    db.commit()
    logger.info(f"Account deleted: {current_user.id}")
    background_tasks.add_task(send_account_deleted_email, result["email"], language)
    return {"deleted": True, "organizations_deleted": result["organizations_deleted"]}


# ---------------------------------------------------------------------------
# Deleting, restoring and handing over an organization
# ---------------------------------------------------------------------------
class OrganizationDeletion(BaseModel):
    password: str
    # The organization's name, typed out, so that it is not deleted by a slip
    name: str


@org_router.post("/current/delete")
def delete_current_organization(
    body: OrganizationDeletion,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(require("org:delete")),
    db: Session = Depends(get_db),
):
    """
    Delete the caller's organization (owners only). It disappears for everyone
    at once and is removed for good after ORG_DELETION_GRACE_DAYS; until then
    an owner can restore it by signing in.
    """
    _confirm_password(current_user, body.password)
    organization = db.query(Organization).filter(Organization.id == org_id).first()
    if body.name.strip().casefold() != organization.name.strip().casefold():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=tr("The name typed does not match the organization's name."))

    people = db.query(OrgMember, User).join(User, User.id == OrgMember.user_id).filter(
        OrgMember.org_id == org_id, OrgMember.status == OrgMemberStatus.ACTIVE).all()
    removed_after = account.schedule_deletion(db, organization, current_user)

    # A paid plan stops renewing; the provider is told once, and a failure there does not keep the data
    subscription = db.query(Subscription).filter(Subscription.org_id == org_id).first()
    billing_note = None
    if subscription:
        from app.services import stripe_billing
        if stripe_billing.enabled() and stripe_billing.has_live_subscription(subscription):
            try:
                stripe_billing.cancel_at_period_end(db, subscription)
            except Exception as error:               # noqa: BLE001
                logger.error(f"Could not stop the subscription of deleted organization {org_id}: {error}")
                billing_note = tr("The paid plan could not be stopped automatically. Cancel it from the payment "
                                  "provider's page, or contact us.")
    db.commit()
    logger.info(f"Organization {org_id} scheduled for deletion by {current_user.email}")

    for member, person in people:
        language = i18n.normalise(person.language or organization.language)
        when = f"{removed_after:%d.%m.%Y}" if language == "ro" else f"{removed_after:%d %B %Y}".lstrip("0")
        background_tasks.add_task(
            send_organization_deleted_email, person.email, organization.name,
            current_user.name or current_user.email, when, member.role == UserRole.OWNER, language)
    return {"deleted": True, "removed_after": removed_after.isoformat(), "billing_note": billing_note}


class Credentials(BaseModel):
    email: EmailStr
    password: str


@auth_router.post("/restore-organization")
@limiter.limit(f"{settings.RATE_LIMIT_AUTH_PER_MINUTE}/minute")
async def restore_organization(request: Request, body: Credentials, db: Session = Depends(get_db)):
    """
    Undo the deletion of the organizations this person owns, while they have
    not been removed yet. Takes the email and password, as signing in does:
    nobody can be signed in to a deleted organization. They sign in afterwards
    as usual.
    """
    _check_lockout(body.email)
    user = db.query(User).filter(User.email == body.email).first()
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        _record_failed_attempt(body.email)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    _clear_failed_attempts(body.email)

    organizations = account.restorable(db, user)
    if not organizations:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail=tr("There is no deleted organization that you can restore."))
    for organization in organizations:
        account.restore(db, organization, user)
    db.commit()
    logger.info(f"Organizations restored by {user.email}: {[str(o.id) for o in organizations]}")
    return {"restored": [organization.name for organization in organizations]}


class OwnershipTransfer(BaseModel):
    member_id: UUID
    password: str


@org_router.post("/transfer-ownership")
def transfer_ownership(
    body: OwnershipTransfer,
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(require("org:delete")),
    db: Session = Depends(get_db),
):
    """Make another active member the owner; the caller becomes an admin. Owners only."""
    _confirm_password(current_user, body.password)
    actor = get_current_membership(current_user, db)
    target = db.query(OrgMember).filter(
        OrgMember.id == body.member_id, OrgMember.org_id == org_id, OrgMember.user_id.isnot(None),
        OrgMember.status == OrgMemberStatus.ACTIVE,
    ).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    if target.id == actor.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=tr("You already own this organization."))
    account.transfer_ownership(db, actor, target, current_user)
    db.commit()
    logger.info(f"Ownership of {org_id} transferred to member {target.id} by {current_user.email}")
    return {"owner_member_id": str(target.id), "your_role": actor.role.value}


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
@org_router.get("/current/export", dependencies=[Depends(throttle("export", 3))])
def export_current_organization(
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(require("org:export")),
    db: Session = Depends(get_db),
):
    """
    Everything the organization holds, as one zip archive: its records as JSON
    (and the findings as CSV too) and the drawings and documents themselves.
    """
    organization = db.query(Organization).filter(Organization.id == org_id).first()
    handle, path = tempfile.mkstemp(prefix="cadvisor-export-", suffix=".zip")
    os.close(handle)
    try:
        result = account.write_export(db, org_id, path, StorageService(), by=current_user)
    except Exception:
        os.unlink(path)
        raise
    audit.record(db, "org.exported", org_id=org_id, user=current_user, resource=("organization", org_id),
                 details={"files": result["files"], "skipped": result["skipped"], "size_bytes": os.path.getsize(path)})
    db.commit()
    name = f"cadvisor-{organization.slug}-{datetime.now(timezone.utc):%Y%m%d}.zip"
    return FileResponse(path, media_type="application/zip", filename=name,
                        background=BackgroundTask(os.unlink, path))
