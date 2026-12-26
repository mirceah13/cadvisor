"""
Authentication utilities
"""
from datetime import datetime, timedelta, timezone
from typing import Optional
import uuid as uuid_module
import redis as redis_lib
import logging
import jwt
from jwt import PyJWTError as JWTError
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models import User

logger = logging.getLogger(__name__)

# Password hashing context (Argon2)
pwd_context = CryptContext(
    schemes=["argon2"],
    deprecated="auto",
    argon2__time_cost=settings.PASSWORD_HASH_TIME_COST,
    argon2__memory_cost=settings.PASSWORD_HASH_MEMORY_COST,
    argon2__parallelism=settings.PASSWORD_HASH_PARALLELISM,
)

# HTTP Bearer token security
security = HTTPBearer()

# Redis client for token blacklist
_redis_client: Optional[redis_lib.Redis] = None


def get_redis() -> redis_lib.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis_lib.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis_client


def _blacklist_key(jti: str) -> str:
    return f"token:blacklist:{jti}"


def blacklist_token(jti: str, expires_in_seconds: int) -> None:
    """Add a token JTI to the Redis blacklist with TTL matching expiry."""
    try:
        get_redis().setex(_blacklist_key(jti), expires_in_seconds, "1")
    except Exception as e:
        logger.error(f"Failed to blacklist token {jti}: {e}")


def is_token_blacklisted(jti: str) -> bool:
    """Return True if the token has been revoked."""
    try:
        return get_redis().exists(_blacklist_key(jti)) == 1
    except Exception as e:
        logger.error(f"Redis error checking blacklist for {jti}: {e}")
        return False


def _session_key(session_id: str) -> str:
    return f"session:ended:{session_id}"


def end_session(session_id: str) -> None:
    """Stop every access token that carries this session id, at once."""
    try:
        get_redis().setex(_session_key(str(session_id)), settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400, "1")
    except Exception as e:
        # The session's row is marked too, so its refresh token is refused; an access token lives out its half hour
        logger.error(f"Failed to end session {session_id}: {e}")


def is_session_ended(session_id: str) -> bool:
    try:
        return get_redis().exists(_session_key(str(session_id))) == 1
    except Exception as e:
        logger.error(f"Redis error checking session {session_id}: {e}")
        return False


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash"""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """Hash a password using Argon2"""
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a JWT access token with a unique JTI for revocation support."""
    to_encode = data.copy()

    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({
        "exp": expire,
        "type": "access",
        "jti": str(uuid_module.uuid4()),
    })
    return jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(data: dict) -> str:
    """Create a JWT refresh token with a unique JTI."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update({
        "exp": expire,
        "type": "refresh",
        "jti": str(uuid_module.uuid4()),
    })
    return jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    """Decode and validate a JWT token"""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    """Get the current authenticated user, rejecting blacklisted tokens."""
    token = credentials.credentials
    payload = decode_token(token)

    # Refresh tokens are only valid at /auth/refresh, never as API credentials
    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Reject revoked tokens
    jti = payload.get("jti")
    if jti and is_token_blacklisted(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Reject tokens of a session that was ended (from another device, or by a password change)
    session_id = payload.get("sid")
    if session_id and is_session_ended(session_id):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has ended",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id: str = payload.get("sub")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        )

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user",
        )

    # The organization this token was issued for (see app.core.org.get_current_membership)
    user.token_org_id = payload.get("org_id")
    user.token_session_id = session_id
    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Get current active user (alias for compatibility)"""
    return current_user
