"""
Organizations endpoints
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
from uuid import UUID
import logging

from app.core import audit, i18n
from app.core.database import get_db
from app.core.rbac import require
from app.core.security import get_current_user
from app.models import User, Organization, OrgMember, UserRole, OrgMemberStatus

router = APIRouter()
logger = logging.getLogger(__name__)


# Schemas
class OrganizationCreate(BaseModel):
    name: str
    description: Optional[str] = None


class OrganizationResponse(BaseModel):
    id: str
    name: str
    slug: str
    description: Optional[str] = None
    # The caller's role there, and whether it is the organization their session is in
    role: Optional[str] = None
    is_current: bool = False
    # What findings, reports and invitations are written in
    language: str = "en"
    # Days a deleted submission or file is kept before its stored copy is removed, and whether that is the default
    retention_days: Optional[int] = None
    retention_is_default: bool = True
    # Days a deleted organization can still be restored
    deletion_wait_days: Optional[int] = None
    
    class Config:
        from_attributes = True


@router.post("", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
async def create_organization(
    request: OrganizationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Create a new organization
    """
    # Generate slug from name
    slug = request.name.lower().replace(" ", "-").replace("_", "-")
    
    # Check if slug exists
    existing = db.query(Organization).filter(Organization.slug == slug).first()
    if existing:
        # Add unique suffix
        import random
        slug = f"{slug}-{random.randint(1000, 9999)}"
    
    # Create organization
    org = Organization(
        name=request.name,
        slug=slug,
        description=request.description,
    )
    db.add(org)
    db.flush()
    
    # Add creator as owner
    membership = OrgMember(
        org_id=org.id,
        user_id=current_user.id,
        role=UserRole.OWNER,
        status=OrgMemberStatus.ACTIVE,
    )
    db.add(membership)
    
    # Create default subscription (trial)
    from app.models import Subscription, SubscriptionStatus
    from datetime import datetime, timedelta
    
    subscription = Subscription(
        org_id=org.id,
        provider="mock",
        plan="trial",
        status=SubscriptionStatus.TRIAL,
        trial_ends_at=datetime.utcnow() + timedelta(days=14),
        limits={
            "max_projects": 3,
            "max_submissions_per_month": 10,
            "max_file_size_mb": 50,
            "max_analysis_per_day": 5,
        },
    )
    db.add(subscription)
    
    db.commit()
    db.refresh(org)
    
    logger.info(f"Organization created: {org.name} by {current_user.email}")
    
    return OrganizationResponse(
        id=str(org.id),
        name=org.name,
        slug=org.slug,
        description=org.description,
    )


@router.get("", response_model=List[OrganizationResponse])
async def list_organizations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    List organizations where user is a member
    """
    memberships = (
        db.query(OrgMember)
        .join(Organization, Organization.id == OrgMember.org_id)
        .filter(
            OrgMember.user_id == current_user.id,
            OrgMember.status == OrgMemberStatus.ACTIVE,
            Organization.is_deleted == False,  # noqa: E712
        )
        .all()
    )
    
    current = get_current_membership(current_user, db)
    return [
        OrganizationResponse(
            id=str(m.organization.id),
            name=m.organization.name,
            slug=m.organization.slug,
            description=m.organization.description,
            role=m.role.value,
            is_current=bool(current and current.id == m.id),
            language=m.organization.language, **_retention(m.organization),
        )
        for m in memberships
        if not m.organization.is_deleted
    ]


# ---------------------------------------------------------------------------
# Team: members, roles and invitations
# ---------------------------------------------------------------------------
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import BackgroundTasks, Request
from pydantic import EmailStr, Field, field_validator

from app.api.v1.endpoints.auth import _validate_password_strength, limiter
from app.core.config import settings
from app.core.email import send_invitation_email
from app.core.org import get_current_membership
from app.core.rbac import enforce_limit, has_permission
from app.core.security import get_password_hash

INVITE_VALID_DAYS = 7

# Who outranks whom. You can only hand out, or act on, roles below your own;
# owners are the exception and can manage everyone, including other owners.
RANK = {
    UserRole.VIEWER: 1,
    UserRole.CONTRIBUTOR: 2,
    UserRole.REVIEWER: 3,
    UserRole.ADMIN: 4,
    UserRole.OWNER: 5,
}


class MemberResponse(BaseModel):
    id: UUID
    user_id: Optional[UUID] = None
    email: Optional[str] = None
    name: Optional[str] = None
    role: str
    status: str
    joined_at: str
    is_you: bool = False


class MemberUpdate(BaseModel):
    role: Optional[UserRole] = None
    status: Optional[OrgMemberStatus] = Field(None, description="active or suspended")


class InvitationCreate(BaseModel):
    email: EmailStr
    role: UserRole = UserRole.VIEWER


class InvitationResponse(BaseModel):
    id: UUID
    email: str
    role: str
    expires_at: Optional[str] = None
    expired: bool = False
    created_at: str


class InvitationAccept(BaseModel):
    token: str = Field(..., min_length=20, max_length=200)
    # Needed only when the invited email has no account yet
    full_name: Optional[str] = Field(None, min_length=1, max_length=255)
    password: Optional[str] = None

    @field_validator("password")
    @classmethod
    def strong_password(cls, v: Optional[str]) -> Optional[str]:
        return _validate_password_strength(v) if v is not None else v


def _hash_token(token: str) -> str:
    """Invite tokens are stored hashed: a database leak must not yield usable invitations."""
    return hashlib.sha256(token.encode()).hexdigest()


def _acting_member(current_user: User, db: Session, permission: Optional[str] = None) -> OrgMember:
    """The caller's membership; 403 if they have none or lack the permission."""
    membership = get_current_membership(current_user, db)
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User must belong to an organization")
    if permission and not has_permission(membership.role, permission):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Your role ({membership.role.value}) does not allow this action",
        )
    return membership


def _may_grant(actor: OrgMember, role: UserRole) -> bool:
    return actor.role == UserRole.OWNER or RANK[role] < RANK[actor.role]


def _target_member(db: Session, actor: OrgMember, member_id: UUID) -> OrgMember:
    """A joined member of the actor's organization that the actor is allowed to manage."""
    target = db.query(OrgMember).filter(
        OrgMember.id == member_id,
        OrgMember.org_id == actor.org_id,
        OrgMember.user_id.isnot(None),
    ).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    if target.id == actor.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot change your own membership")
    if not _may_grant(actor, target.role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"A {actor.role.value} cannot manage a {target.role.value}",
        )
    return target


def _ensure_another_owner(db: Session, target: OrgMember) -> None:
    """Refuse to leave an organization without an active owner."""
    if target.role != UserRole.OWNER or target.status != OrgMemberStatus.ACTIVE:
        return
    other_owners = db.query(OrgMember).filter(
        OrgMember.org_id == target.org_id,
        OrgMember.role == UserRole.OWNER,
        OrgMember.status == OrgMemberStatus.ACTIVE,
        OrgMember.id != target.id,
    ).count()
    if other_owners == 0:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An organization must keep at least one owner")


def _member_response(member: OrgMember, user: Optional[User], you: UUID) -> MemberResponse:
    return MemberResponse(
        id=member.id,
        user_id=member.user_id,
        email=user.email if user else member.invited_email,
        name=user.name if user else None,
        role=member.role.value,
        status=member.status.value,
        joined_at=member.created_at.isoformat(),
        is_you=member.user_id == you,
    )


def _invitation_response(member: OrgMember) -> InvitationResponse:
    expires = member.invite_expires_at
    return InvitationResponse(
        id=member.id,
        email=member.invited_email or "",
        role=member.role.value,
        expires_at=expires.isoformat() if expires else None,
        expired=bool(expires and expires < datetime.now(timezone.utc)),
        created_at=member.created_at.isoformat(),
    )


def _retention(organization: Organization) -> dict:
    return {
        "retention_days": organization.retention_days or settings.SOFT_DELETE_RETENTION_DAYS,
        "retention_is_default": organization.retention_days is None,
        "deletion_wait_days": settings.ORG_DELETION_GRACE_DAYS,
    }


class OrganizationSettings(BaseModel):
    language: Optional[str] = None
    # Days a deleted submission or file is kept (7 to 365); 0 goes back to the installation's default
    retention_days: Optional[int] = Field(None, ge=0, le=365)


@router.patch("/current", response_model=OrganizationResponse)
def update_current_organization(
    body: OrganizationSettings,
    current_user: User = Depends(get_current_user),
    org_id: UUID = Depends(require("org:update")),
    db: Session = Depends(get_db),
):
    """
    The language the organization's findings, reports and invitations are
    written in. Findings already made keep the language they were written in.
    """
    organization = db.query(Organization).filter(Organization.id == org_id).first()
    membership = get_current_membership(current_user, db)
    if body.language is None and body.retention_days is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Nothing to change")
    language = str(body.language or organization.language).strip().lower()
    if language not in i18n.LANGUAGES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=f"language must be one of: {', '.join(i18n.LANGUAGES)}")
    if body.retention_days is not None:
        days = body.retention_days or None
        if days is not None and days < 7:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                                detail="retention_days must be between 7 and 365")
        if days != organization.retention_days:
            audit.record(db, "org.retention_changed", org_id=org_id, user=current_user,
                         resource=("organization", org_id),
                         details={"changes": audit.changes(
                             {"retention_days": organization.retention_days or settings.SOFT_DELETE_RETENTION_DAYS},
                             {"retention_days": days or settings.SOFT_DELETE_RETENTION_DAYS})})
            organization.retention_days = days
            db.commit()
    if organization.language != language:
        audit.record(db, "org.language_changed", org_id=org_id, user=current_user,
                     resource=("organization", org_id),
                     details={"changes": audit.changes({"language": organization.language}, {"language": language})})
        organization.language = language
        db.commit()
    return OrganizationResponse(
        id=str(organization.id), name=organization.name, slug=organization.slug,
        description=organization.description, role=membership.role.value, is_current=True,
        language=organization.language, **_retention(organization),
    )


@router.get("/members", response_model=List[MemberResponse])
def list_members(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Members of the caller's organization (pending invitations are listed separately)."""
    actor = _acting_member(current_user, db)
    rows = db.query(OrgMember, User).join(User, OrgMember.user_id == User.id).filter(
        OrgMember.org_id == actor.org_id,
    ).order_by(OrgMember.created_at.asc()).all()
    return [_member_response(member, user, current_user.id) for member, user in rows]


@router.patch("/members/{member_id}", response_model=MemberResponse)
def update_member(
    member_id: UUID,
    update: MemberUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Change a member's role, or suspend / reactivate them.

    Admins manage roles below admin; owners manage everyone and are the only
    ones who can make someone an admin or an owner.
    """
    actor = _acting_member(current_user, db, "org:invite")
    target = _target_member(db, actor, member_id)

    if update.role is None and update.status is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide a role and/or a status")

    person = db.query(User).filter(User.id == target.user_id).first()
    who = {"member": person.email if person else target.invited_email}

    if update.role is not None and update.role != target.role:
        if not _may_grant(actor, update.role):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"A {actor.role.value} cannot make someone {update.role.value}",
            )
        _ensure_another_owner(db, target)
        audit.record(db, "member.role_changed", org_id=actor.org_id, user=current_user,
                     resource=("member", target.id),
                     details={**who, "changes": {"role": {"from": target.role.value, "to": update.role.value}}})
        target.role = update.role

    if update.status is not None and update.status != target.status:
        if update.status == OrgMemberStatus.INVITED:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Status must be active or suspended")
        if update.status == OrgMemberStatus.SUSPENDED:
            _ensure_another_owner(db, target)
        audit.record(db, "member.suspended" if update.status == OrgMemberStatus.SUSPENDED else "member.restored",
                     org_id=actor.org_id, user=current_user, resource=("member", target.id), details=who)
        target.status = update.status

    db.commit()
    db.refresh(target)
    logger.info(f"Member {target.id} updated by {current_user.email}: role={target.role.value} status={target.status.value}")
    user = db.query(User).filter(User.id == target.user_id).first()
    return _member_response(target, user, current_user.id)


@router.delete("/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    member_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove a member from the organization (owners only). Their account is not deleted."""
    actor = _acting_member(current_user, db, "org:remove_member")
    target = _target_member(db, actor, member_id)
    _ensure_another_owner(db, target)
    person = db.query(User).filter(User.id == target.user_id).first()
    audit.record(db, "member.removed", org_id=actor.org_id, user=current_user, resource=("member", target.id),
                 details={"member": person.email if person else target.invited_email, "role": target.role.value})
    db.delete(target)
    db.commit()
    logger.info(f"Member {member_id} removed from org {actor.org_id} by {current_user.email}")


@router.post("/invitations", response_model=InvitationResponse, status_code=status.HTTP_201_CREATED)
def invite_member(
    body: InvitationCreate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Invite someone by email. Inviting an address that already has a pending
    invitation renews it (new link, new expiry, possibly a new role).
    """
    actor = _acting_member(current_user, db, "org:invite")
    if body.role == UserRole.OWNER or not _may_grant(actor, body.role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"A {actor.role.value} cannot invite someone as {body.role.value}",
        )

    email = body.email.strip().lower()
    already_member = db.query(OrgMember).join(User, OrgMember.user_id == User.id).filter(
        OrgMember.org_id == actor.org_id,
        func.lower(User.email) == email,
    ).first()
    if already_member:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This person is already a member")

    invitation = db.query(OrgMember).filter(
        OrgMember.org_id == actor.org_id,
        OrgMember.status == OrgMemberStatus.INVITED,
        func.lower(OrgMember.invited_email) == email,
    ).first()
    if invitation is None:
        # A new seat: the plan's team size (and trial state) applies
        enforce_limit(db, actor.org_id, "team_members")
        invitation = OrgMember(org_id=actor.org_id, status=OrgMemberStatus.INVITED, invited_email=email)
        db.add(invitation)

    token = secrets.token_urlsafe(32)
    invitation.role = body.role
    invitation.invite_token = _hash_token(token)
    invitation.invite_expires_at = datetime.now(timezone.utc) + timedelta(days=INVITE_VALID_DAYS)
    db.flush()
    audit.record(db, "member.invited", org_id=actor.org_id, user=current_user, resource=("member", invitation.id),
                 details={"member": email, "role": body.role.value})
    db.commit()
    db.refresh(invitation)

    organization = db.query(Organization).filter(Organization.id == actor.org_id).first()
    logger.info(f"Invitation to org {actor.org_id} as {body.role.value} created by {current_user.email}")
    if settings.DEBUG and settings.ENVIRONMENT == "development":
        logger.info(f"[DEV] Invitation link: {settings.FRONTEND_URL}/auth/accept-invite?token={token}")
    background_tasks.add_task(
        send_invitation_email, email, token, organization.name,
        current_user.name or current_user.email, body.role.value, organization.language,
    )
    return _invitation_response(invitation)


@router.get("/invitations", response_model=List[InvitationResponse])
def list_invitations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Pending invitations of the caller's organization."""
    actor = _acting_member(current_user, db, "org:invite")
    invitations = db.query(OrgMember).filter(
        OrgMember.org_id == actor.org_id,
        OrgMember.status == OrgMemberStatus.INVITED,
    ).order_by(OrgMember.created_at.desc()).all()
    return [_invitation_response(i) for i in invitations]


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invitation(
    invitation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Revoke a pending invitation; its link stops working."""
    actor = _acting_member(current_user, db, "org:invite")
    invitation = db.query(OrgMember).filter(
        OrgMember.id == invitation_id,
        OrgMember.org_id == actor.org_id,
        OrgMember.status == OrgMemberStatus.INVITED,
    ).first()
    if not invitation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    audit.record(db, "member.invitation_cancelled", org_id=actor.org_id, user=current_user,
                 resource=("member", invitation.id),
                 details={"member": invitation.invited_email, "role": invitation.role.value})
    db.delete(invitation)
    db.commit()


def _valid_invitation(db: Session, token: str) -> OrgMember:
    invitation = db.query(OrgMember).filter(
        OrgMember.invite_token == _hash_token(token),
        OrgMember.status == OrgMemberStatus.INVITED,
    ).first()
    if (
        not invitation
        or not invitation.invite_expires_at
        or invitation.invite_expires_at < datetime.now(timezone.utc)
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired invitation")
    return invitation


@router.get("/invitations/lookup")
@limiter.limit(f"{settings.RATE_LIMIT_AUTH_PER_MINUTE * 4}/minute")
def lookup_invitation(request: Request, token: str, db: Session = Depends(get_db)):
    """What an invitation link is for, so the accept page can show it. Public: the token is the proof."""
    invitation = _valid_invitation(db, token)
    organization = db.query(Organization).filter(Organization.id == invitation.org_id).first()
    has_account = db.query(User.id).filter(func.lower(User.email) == invitation.invited_email).first() is not None
    return {
        "organization": organization.name,
        "email": invitation.invited_email,
        "role": invitation.role.value,
        "has_account": has_account,
    }


@router.post("/invitations/accept")
@limiter.limit(f"{settings.RATE_LIMIT_AUTH_PER_MINUTE}/minute")
def accept_invitation(request: Request, body: InvitationAccept, db: Session = Depends(get_db)):
    """
    Accept an invitation. Public: the token was emailed to the invited address,
    so holding it proves control of that address.

    If the address has no account yet, full_name and password create one
    (without a personal organization). No session is issued: sign in afterwards.
    """
    invitation = _valid_invitation(db, body.token)
    user = db.query(User).filter(func.lower(User.email) == invitation.invited_email).first()
    created = user is None

    if created:
        if not body.full_name or not body.password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="full_name and password are required to create your account",
            )
        user = User(
            email=invitation.invited_email,
            password_hash=get_password_hash(body.password),
            name=body.full_name.strip(),
            is_active=True,
            email_verified=True,  # the invitation link reached this address
        )
        db.add(user)
        db.flush()
    elif not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired invitation")

    invitation.user_id = user.id
    invitation.status = OrgMemberStatus.ACTIVE
    invitation.invite_token = None
    invitation.invite_expires_at = None
    audit.record(db, "member.joined", org_id=invitation.org_id, user=user, resource=("member", invitation.id),
                 details={"member": user.email, "role": invitation.role.value, "account_created": created})
    db.commit()

    organization = db.query(Organization).filter(Organization.id == invitation.org_id).first()
    logger.info(f"Invitation accepted: {user.email} joined org {invitation.org_id} as {invitation.role.value}")
    return {
        "message": "Invitation accepted. Sign in to continue.",
        "email": user.email,
        "organization": organization.name,
        "organization_id": str(invitation.org_id),
        "role": invitation.role.value,
        "account_created": created,
    }
