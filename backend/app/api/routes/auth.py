"""/api/auth - login, session and identity."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth.deps import (
    ROLE_NAVIGATION, ROLE_PERMISSIONS, get_current_user, write_audit,
)
from app.auth.security import create_access_token, verify_password
from app.database.session import get_db
from app.models.entities import User
from app.schemas.schemas import LoginRequest, LoginResponse, MessageResponse, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id, username=user.username, email=user.email,
        full_name=user.full_name, role=user.role_name,
        is_active=user.is_active, last_login=user.last_login,
    )


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """
    The role is resolved from the database and signed into the token - the
    client never gets to state its own role (spec section 23).
    """
    user = db.query(User).filter(User.username == payload.username.strip()).first()

    # Same message and code for unknown user and wrong password, so the endpoint
    # cannot be used to enumerate valid usernames.
    if not user or not verify_password(payload.password, user.hashed_password):
        write_audit(db, None, "login_failed", "user", payload.username,
                    {"reason": "invalid_credentials"},
                    ip=request.client.host if request.client else "")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Incorrect username or password.")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="This account has been deactivated.")

    token, expires_in = create_access_token(user.username, user.role_name, user.id)
    user.last_login = datetime.now(timezone.utc)
    write_audit(db, user, "login", "user", user.username, {},
                ip=request.client.host if request.client else "")

    return LoginResponse(
        access_token=token, expires_in=expires_in, user=_user_out(user),
        permissions=ROLE_PERMISSIONS.get(user.role_name, []),
        navigation=ROLE_NAVIGATION.get(user.role_name, []),
    )


@router.get("/me", response_model=LoginResponse)
def me(user: User = Depends(get_current_user)):
    """Re-hydrate a session on page refresh without a second password prompt."""
    token, expires_in = create_access_token(user.username, user.role_name, user.id)
    return LoginResponse(
        access_token=token, expires_in=expires_in, user=_user_out(user),
        permissions=ROLE_PERMISSIONS.get(user.role_name, []),
        navigation=ROLE_NAVIGATION.get(user.role_name, []),
    )


@router.post("/logout", response_model=MessageResponse)
def logout(request: Request, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    write_audit(db, user, "logout", "user", user.username, {},
                ip=request.client.host if request.client else "")
    return MessageResponse(message="Signed out.")
