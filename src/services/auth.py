from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.db.base import get_db
from src.db.models import AccountStatus, AdminRole, Role, User

JWT_ALGORITHM = "HS256"

# Not a real user's hash — a fixed, valid bcrypt hash to compare against when no
# account exists for the given email, so bcrypt.checkpw always runs (see login() in
# src/api/auth.py). Without this, a nonexistent-email login short-circuits before
# ever hashing, and the ~50-200ms bcrypt cost that DOES run for a real email becomes a
# timing side-channel an attacker can use to enumerate which emails have accounts,
# even though the error message itself is identical either way.
_DUMMY_PASSWORD_HASH = "$2b$12$rfb6tFnaNS2Swr31ZyyRSOjJsrYfASTnAbjuAtKQnQedMqEyhuBGq"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        # password_hash isn't a valid bcrypt hash (e.g. a legacy/placeholder hash)
        return False


def create_access_token(user_id: int, role: str) -> str:
    settings = get_settings()
    expires_at = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": str(user_id), "role": role, "exp": expires_at}
    return jwt.encode(payload, settings.secret_key, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None


async def get_current_user(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    settings = get_settings()
    token = request.cookies.get(settings.auth_cookie_name)
    if token is None:
        raise HTTPException(status_code=401, detail="Not authenticated")

    payload = decode_access_token(token)
    if payload is None:
        raise HTTPException(status_code=401, detail="Invalid or expired session")

    user = await db.get(User, int(payload["sub"]))
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    if user.status == AccountStatus.locked:
        raise HTTPException(status_code=403, detail="Account is locked")
    return user


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != Role.admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


def effective_admin_role(user: User) -> AdminRole:
    """Resolve legacy admin rows safely during the RBAC rollout."""
    if user.role != Role.admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    if user.admin_role is None:
        return AdminRole.super_admin
    try:
        return AdminRole(user.admin_role)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="Invalid admin permission configuration") from exc


def require_admin_roles(*allowed: AdminRole):
    async def dependency(user: User = Depends(require_admin)) -> User:
        if effective_admin_role(user) not in allowed:
            raise HTTPException(status_code=403, detail="Insufficient admin permission")
        return user

    return dependency
