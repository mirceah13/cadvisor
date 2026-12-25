"""
Authentication endpoints
"""
import hashlib
import re
import secrets
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field, field_validator
from slugify import slugify
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core import audit, i18n
from app.core.i18n import tr
from app.core.database import get_db
from app.core.org import get_current_membership
from app.core.email import (
    send_password_changed_email,
    send_password_reset_email,
    send_verification_email,
)
from app.services import account
from app.core.security import (
    blacklist_token,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    get_password_hash,
    is_token_blacklisted,
    verify_password,
)
from app.models import (
    OrgMember,
    OrgMemberStatus,
    Organization,
    Subscription,
    SubscriptionStatus,
    User,
    UserRole,
    UserSession,
)

router = APIRouter()
logger = logging.getLogger(__name__)
security = HTTPBearer()
limiter = Limiter(key_func=get_remote_address)

# ---------------------------------------------------------------------------
# Redis-based account lockout helpers
# ---------------------------------------------------------------------------
_LOCKOUT_PREFIX = "auth:lockout:"
_FAIL_PREFIX = "auth:fails:"
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 15 * 60   # 15 minutes
FAIL_WINDOW_SECONDS = 10 * 60  # sliding 10-minute window


def _redis():
    from app.core.security import get_redis
    return get_redis()


def _check_lockout(email: str) -> None:
    """Raise 429 if the account is currently locked out."""
    try:
        r = _redis()
        if r.exists(f"{_LOCKOUT_PREFIX}{email}"):
            ttl = r.ttl(f"{_LOCKOUT_PREFIX}{email}")
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Account temporarily locked. Try again in {ttl // 60 + 1} minutes.",
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Redis lockout check failed: {e}")


def _record_failed_attempt(email: str) -> bool:
    """Increment failed login counter; lock account after MAX_FAILED_ATTEMPTS."""
    try:
        r = _redis()
        key = f"{_FAIL_PREFIX}{email}"
        count = r.incr(key)
        r.expire(key, FAIL_WINDOW_SECONDS)
        if count >= MAX_FAILED_ATTEMPTS:
            r.setex(f"{_LOCKOUT_PREFIX}{email}", LOCKOUT_SECONDS, "1")
            r.delete(key)
            return True
    except Exception as e:
        logger.error(f"Redis failed attempt recording failed: {e}")
    return False


def _hash_token(token: str) -> str:
    """One-time tokens are stored hashed: a copy of the database must not yield a working link."""
    return hashlib.sha256(token.encode()).hexdigest()


def _home_org(user: User, db: Session):
    """The organization an account event is filed under: the one the user acts in."""
    membership = get_current_membership(user, db)
    return membership.org_id if membership else None


def _language_of(user: User, db: Session) -> str:
    """The language to write to a person in: the one they chose, else their organization's."""
    if user.language:
        return i18n.normalise(user.language)
    membership = get_current_membership(user, db)
    return i18n.normalise(membership.organization.language if membership else None)


def _clear_failed_attempts(email: str) -> None:
    try:
        _redis().delete(f"{_FAIL_PREFIX}{email}")
    except Exception as e:
        logger.error(f"Redis clear attempts failed: {e}")


# ---------------------------------------------------------------------------
# Password policy
# ---------------------------------------------------------------------------
_PASS_RE = re.compile(
    r'^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[!@#$%^&*()_+\-=\[\]{};\':"\\|,.<>\/?]).{8,}$'
)


def _validate_password_strength(password: str) -> str:
    if not _PASS_RE.match(password):
        raise ValueError(
            "Password must be at least 8 characters and contain uppercase, "
            "lowercase, a digit, and a special character."
        )
    return password


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------
class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8)
    full_name: str
    organization_name: str
    # The interface language at sign-up: the organization starts in it
    language: Optional[str] = None
    # They ticked the box agreeing to the terms and the privacy notice
    accept_terms: bool = False

    @field_validator("password")
    @classmethod
    def strong_password(cls, v: str) -> str:
        return _validate_password_strength(v)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: dict


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8)

    @field_validator("new_password")
    @classmethod
    def strong_new_password(cls, v: str) -> str:
        return _validate_password_strength(v)


class PasswordResetRequestSchema(BaseModel):
    email: EmailStr


class PasswordResetConfirmSchema(BaseModel):
    token: str
    new_password: str = Field(..., min_length=8)

    @field_validator("new_password")
    @classmethod
    def strong_reset_password(cls, v: str) -> str:
        return _validate_password_strength(v)


class EmailVerifySchema(BaseModel):
    token: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _token_data(user: User, org_id, session_id: Optional[str] = None) -> dict:
    data = {"sub": str(user.id), "email": user.email, "org_id": str(org_id)}
    if session_id:
        data["sid"] = str(session_id)      # the sign-in these tokens belong to (app.services.account)
    return data


def _unique_slug(db: Session, name: str) -> str:
    """A slug no organization has yet, deleted ones included."""
    base = slugify(name) or "organization"
    slug = base
    while db.query(Organization).filter(Organization.slug == slug).first():
        slug = f"{base}-{secrets.token_hex(2)}"
    return slug


def _user_payload(user: User, org_member: OrgMember) -> dict:
    return {
        "id": str(user.id),
        "email": user.email,
        "name": user.name,
        "organization_id": str(org_member.org_id),
        "role": org_member.role.value,
        "language": user.language,
    }


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(f"{settings.RATE_LIMIT_AUTH_PER_MINUTE}/minute")
async def register(request: Request, body: SignupRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Create a new user account with organization."""
    if db.query(User).filter(User.email == body.email).first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    organization = Organization(
        name=body.organization_name,
        slug=_unique_slug(db, body.organization_name),
        language=i18n.normalise(body.language),
    )
    db.add(organization)
    db.flush()

    subscription = Subscription(
        org_id=organization.id,
        provider="trial",
        plan="trial",
        status=SubscriptionStatus.TRIAL,
        trial_ends_at=datetime.now(timezone.utc) + timedelta(days=14),
        limits={
            "max_projects": 3,
            "max_submissions_per_month": 10,
            "max_users": 3,
            "max_storage_gb": 5,
        },
    )
    db.add(subscription)
    db.flush()

    verify_token = secrets.token_urlsafe(32)
    user = User(
        email=body.email,
        password_hash=get_password_hash(body.password),
        name=body.full_name,
        is_active=True,
        email_verified=False,
        email_verify_token=_hash_token(verify_token),
        email_verify_token_expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        language=i18n.normalise(body.language) if body.language else None,
        terms_accepted_at=datetime.now(timezone.utc) if body.accept_terms else None,
    )
    db.add(user)
    db.flush()

    org_member = OrgMember(
        org_id=organization.id,
        user_id=user.id,
        role=UserRole.OWNER,  # the founder owns the organization (billing, deletion)
        status=OrgMemberStatus.ACTIVE,
    )
    db.add(org_member)
    audit.record(db, "auth.registered", org_id=organization.id, user=user,
                 details={"organization": organization.name})
    session_id = account.start_session(db, user)
    db.commit()
    db.refresh(user)

    logger.info(f"User registered: {user.email}, org: {organization.name}")
    if settings.DEBUG and settings.ENVIRONMENT == "development":
        logger.info(f"[DEV] Email verification token for {user.email}: {verify_token}")
    background_tasks.add_task(send_verification_email, user.email, verify_token, organization.language)

    data = _token_data(user, organization.id, session_id)
    return TokenResponse(
        access_token=create_access_token(data),
        refresh_token=create_refresh_token(data),
        user=_user_payload(user, org_member),
    )


@router.post("/login", response_model=TokenResponse)
@limiter.limit(f"{settings.RATE_LIMIT_AUTH_PER_MINUTE}/minute")
async def login(request: Request, body: LoginRequest, db: Session = Depends(get_db)):
    """Login with email and password."""
    _check_lockout(body.email)

    user = db.query(User).filter(User.email == body.email).first()
    if not user or not verify_password(body.password, user.password_hash):
        locked = _record_failed_attempt(body.email)
        if user:
            # Only for real accounts: their organization should see someone trying the door
            audit.record(db, "auth.locked_out" if locked else "auth.sign_in_failed",
                         org_id=_home_org(user, db), user=user)
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    org_member = get_current_membership(user, db)
    if not org_member:
        # The password was right. If their organization was deleted and is still waiting
        # to be removed, say so: an owner can restore it with the same email and password.
        waiting = account.pending_deletion(db, user)
        if waiting:
            _clear_failed_attempts(body.email)
            can_restore = any(o.id == waiting.id for o in account.restorable(db, user))
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "organization_deleted",
                    "message": tr("This organization was deleted and is waiting to be removed for good."),
                    "organization": waiting.name,
                    "removed_after": waiting.purge_after.isoformat() if waiting.purge_after else None,
                    "can_restore": can_restore,
                },
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    _clear_failed_attempts(body.email)
    user.last_login_at = datetime.now(timezone.utc)
    audit.record(db, "auth.signed_in", org_id=org_member.org_id, user=user)
    session_id = account.start_session(db, user)
    db.commit()

    logger.info(f"User logged in: {user.email}")
    data = _token_data(user, org_member.org_id, session_id)
    return TokenResponse(
        access_token=create_access_token(data),
        refresh_token=create_refresh_token(data),
        user=_user_payload(user, org_member),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(request: RefreshRequest, db: Session = Depends(get_db)):
    """Exchange a valid refresh token for a new access + refresh token pair."""
    try:
        payload = decode_token(request.refresh_token)
    except HTTPException:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    if payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")

    jti = payload.get("jti")
    if jti:
        if is_token_blacklisted(jti):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has already been used",
            )
        exp = payload.get("exp", 0)
        remaining = int(exp - datetime.now(timezone.utc).timestamp())
        if remaining > 0:
            blacklist_token(jti, remaining)

    user = db.query(User).filter(User.id == payload.get("sub")).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    # Stay in the organization the refresh token was issued for
    org_member = get_current_membership(user, db, preferred_org_id=payload.get("org_id"))
    if not org_member:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No active org membership")

    # Stay in the same sign-in, unless it was ended from elsewhere
    session_id = payload.get("sid")
    if session_id:
        session = db.query(UserSession).filter(UserSession.id == session_id, UserSession.user_id == user.id).first()
        if not session or session.revoked_at is not None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has ended")
        session.last_seen_at = datetime.now(timezone.utc)
    else:
        session_id = account.start_session(db, user)      # a token from before sessions were kept
    db.commit()

    data = _token_data(user, org_member.org_id, session_id)
    return TokenResponse(
        access_token=create_access_token(data),
        refresh_token=create_refresh_token(data),
        user=_user_payload(user, org_member),
    )


class SwitchOrganizationRequest(BaseModel):
    organization_id: UUID


@router.post("/switch-organization", response_model=TokenResponse)
async def switch_organization(
    body: SwitchOrganizationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """New tokens for another organization the user is an active member of."""
    org_member = db.query(OrgMember).filter(
        OrgMember.user_id == current_user.id,
        OrgMember.org_id == body.organization_id,
        OrgMember.status == OrgMemberStatus.ACTIVE,
    ).first()
    if not org_member or org_member.organization.is_deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    audit.record(db, "auth.switched_organization", org_id=org_member.org_id, user=current_user)
    db.commit()
    data = _token_data(current_user, org_member.org_id, getattr(current_user, "token_session_id", None))
    return TokenResponse(
        access_token=create_access_token(data),
        refresh_token=create_refresh_token(data),
        user=_user_payload(current_user, org_member),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(credentials: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)):
    """Revoke the current access token and end the sign-in it belongs to, so its refresh token stops too."""
    try:
        payload = decode_token(credentials.credentials)
        jti = payload.get("jti")
        exp = payload.get("exp", 0)
        if jti:
            remaining = int(exp - datetime.now(timezone.utc).timestamp())
            if remaining > 0:
                blacklist_token(jti, remaining)
        session_id = payload.get("sid")
        if session_id:
            session = db.query(UserSession).filter(UserSession.id == session_id).first()
            if session and session.revoked_at is None:
                account.end_session(db, session)
                db.commit()
    except HTTPException:
        pass  # Already invalid — fine


@router.post("/verify-email")
async def verify_email(request: EmailVerifySchema, db: Session = Depends(get_db)):
    """Mark email as verified using the one-time token sent at registration."""
    user = db.query(User).filter(User.email_verify_token == _hash_token(request.token)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired verification token")
    if user.email_verify_token_expires_at and user.email_verify_token_expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired verification token")
    user.email_verified = True
    user.email_verify_token = None
    user.email_verify_token_expires_at = None
    audit.record(db, "auth.email_verified", org_id=_home_org(user, db), user=user)
    db.commit()
    return {"message": "Email verified successfully"}


@router.post("/forgot-password", status_code=status.HTTP_204_NO_CONTENT)
async def forgot_password(request: PasswordResetRequestSchema, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Request a password-reset link. Always 204 to avoid user enumeration."""
    user = db.query(User).filter(User.email == request.email).first()
    if user and user.is_active:
        reset_token = secrets.token_urlsafe(32)
        user.password_reset_token = _hash_token(reset_token)
        user.password_reset_token_expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
        audit.record(db, "auth.password_reset_requested", org_id=_home_org(user, db), user=user)
        db.commit()
        if settings.DEBUG and settings.ENVIRONMENT == "development":
            logger.info(f"[DEV] Password reset token for {user.email}: {reset_token}")
        background_tasks.add_task(send_password_reset_email, user.email, reset_token, _language_of(user, db))


@router.post("/reset-password")
async def reset_password(request: PasswordResetConfirmSchema, db: Session = Depends(get_db)):
    """Reset the password using the token from the forgot-password email."""
    user = db.query(User).filter(User.password_reset_token == _hash_token(request.token)).first()
    if not user or (
        user.password_reset_token_expires_at and user.password_reset_token_expires_at < datetime.now(timezone.utc)
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token")
    user.password_hash = get_password_hash(request.new_password)
    user.password_reset_token = None
    user.password_reset_token_expires_at = None
    account.end_sessions(db, user.id)        # whoever was signed in with the old password is signed out
    audit.record(db, "auth.password_reset", org_id=_home_org(user, db), user=user)
    db.commit()
    logger.info(f"Password reset for user: {user.email}")
    return {"message": "Password reset successfully"}


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    request: PasswordChangeRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change the authenticated user''s password."""
    if not verify_password(request.current_password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    current_user.password_hash = get_password_hash(request.new_password)
    # Every other device is signed out; this one stays
    account.end_sessions(db, current_user.id, keep=getattr(current_user, "token_session_id", None))
    audit.record(db, "auth.password_changed", org_id=_home_org(current_user, db), user=current_user)
    db.commit()
    logger.info(f"Password changed for: {current_user.email}")
    background_tasks.add_task(send_password_changed_email, current_user.email, _language_of(current_user, db))


@router.get("/me")
async def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get current authenticated user."""
    org_member = get_current_membership(current_user, db)
    return {
        "id": str(current_user.id),
        "email": current_user.email,
        "name": current_user.name,
        "email_verified": current_user.email_verified,
        "is_active": current_user.is_active,
        "organization_id": str(org_member.org_id) if org_member else None,
        "role": org_member.role.value if org_member else None,
        "language": current_user.language,
        "organization_language": org_member.organization.language if org_member else None,
    }


class LanguageChoice(BaseModel):
    language: str

    @field_validator("language")
    @classmethod
    def known(cls, v: str) -> str:
        if str(v).strip().lower() not in i18n.LANGUAGES:
            raise ValueError(f"language must be one of: {', '.join(i18n.LANGUAGES)}")
        return str(v).strip().lower()


@router.put("/me/language")
async def set_my_language(
    body: LanguageChoice,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The language of the interface a person chose. Emails to them follow it."""
    current_user.language = body.language
    db.commit()
    return {"language": current_user.language}
