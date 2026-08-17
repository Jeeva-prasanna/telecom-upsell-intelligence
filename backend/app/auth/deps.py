"""
Authentication + role-based authorization dependencies.

Enforced on the BACKEND, not just hidden in the React router (spec section 22).
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.auth.security import decode_access_token
from app.database.session import get_db
from app.models.entities import AuditLog, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

# --------------------------------------------------------------------------
# Roles and what each one may do
# --------------------------------------------------------------------------
ADMIN = "admin"
ANALYST = "analyst"
EMPLOYEE = "employee"
MANAGER = "manager"

ALL_ROLES = (ADMIN, ANALYST, EMPLOYEE, MANAGER)

ROLE_PERMISSIONS: dict[str, list[str]] = {
    ADMIN: [
        "dashboard:view", "customers:view", "customers:assign", "predict:run",
        "explain:view", "outreach:view", "outreach:record", "upload:data",
        "quality:view", "model:view", "model:manage", "reports:view",
        "reports:generate", "users:manage", "audit:view", "rules:configure",
        "team:view",
    ],
    ANALYST: [
        "dashboard:view", "customers:view", "predict:run", "explain:view",
        "outreach:view", "outreach:record", "upload:data", "quality:view",
        "model:view", "reports:view", "reports:generate",
    ],
    EMPLOYEE: [
        "dashboard:view", "customers:view", "predict:run", "explain:view",
        "outreach:view", "outreach:record",
    ],
    MANAGER: [
        "dashboard:view", "customers:view", "explain:view", "outreach:view",
        "reports:view", "reports:generate", "team:view", "model:view",
        "quality:view",
    ],
}

# Sidebar entries each role may see. The frontend asks the API for this list -
# it is never hardcoded in React (spec section 24).
ROLE_NAVIGATION: dict[str, list[str]] = {
    ADMIN: ["dashboard", "prediction", "high-potential", "outreach", "explorer",
            "bulk-upload", "data-quality", "model-performance", "reports", "settings"],
    ANALYST: ["dashboard", "prediction", "high-potential", "outreach", "explorer",
              "bulk-upload", "data-quality", "model-performance", "reports"],
    EMPLOYEE: ["dashboard", "prediction", "high-potential", "outreach", "explorer"],
    MANAGER: ["dashboard", "high-potential", "outreach", "explorer",
              "model-performance", "reports"],
}


def get_current_user(request: Request,
                     token: str | None = Depends(oauth2_scheme),
                     db: Session = Depends(get_db)) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated or session expired.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise credentials_error

    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        raise credentials_error

    user = db.query(User).filter(User.username == payload["sub"]).first()
    if not user or not user.is_active:
        raise credentials_error

    request.state.user = user
    return user


def require_permissions(*required: str) -> Callable:
    """Dependency factory: 403 unless the caller's role holds every permission."""

    def _checker(user: User = Depends(get_current_user)) -> User:
        granted = set(ROLE_PERMISSIONS.get(user.role_name, []))
        missing = [p for p in required if p not in granted]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(f"Your role ({user.role_name}) is not permitted to perform "
                        f"this action. Missing: {', '.join(missing)}"),
            )
        return user

    return _checker


def require_roles(*roles: str) -> Callable:
    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role_name not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires one of: {', '.join(roles)}.",
            )
        return user

    return _checker


def write_audit(db: Session, user: User | None, action: str, entity_type: str = "",
                entity_id: str = "", detail: dict | None = None,
                ip: str = "", commit: bool = True) -> None:
    """Append-only audit trail (spec sections 32 & 37)."""
    db.add(AuditLog(
        user_id=user.id if user else None,
        username=user.username if user else "anonymous",
        action=action, entity_type=entity_type, entity_id=str(entity_id),
        detail=detail or {}, ip_address=ip,
    ))
    if commit:
        db.commit()
