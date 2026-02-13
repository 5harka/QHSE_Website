# app/services/auth.py
from __future__ import annotations

from typing import Optional

from fastapi import Depends, Request, HTTPException, status
from sqlalchemy.orm import Session
from passlib.context import CryptContext

from app.db.session import get_db
from app.models.user import User

# ---------------------------
# Password hashing
# ---------------------------
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain_password: str) -> str:
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    return pwd_context.verify(plain_password, hashed)


# ---------------------------
# Session helpers (login/logout)
# ---------------------------
def login_user(request: Request, user: User) -> None:
    """
    Persist the logged-in user in the session.
    """
    request.session["user_id"] = user.id
    request.session["role"] = (user.role or "").upper()

    # Keep useful identity bits for stamping/audit without extra DB hits
    request.session["email"] = getattr(user, "email", None)
    request.session["name"] = getattr(user, "name", None)
    # NEW: stash Consultant/Contractor-specific info
    request.session["consultant_role"] = getattr(user, "consultant_role", None)
    request.session["client"] = getattr(user, "client", None)


def logout_user(request: Request) -> None:
    request.session.clear()


# ---------------------------
# Lightweight accessors
# ---------------------------
def get_user_safe_from_session(request: Request) -> dict | None:
    uid = request.session.get("user_id")
    if not uid:
        return None
    return {
        "id": uid,
        "role": request.session.get("role"),
        "email": request.session.get("email"),
        "name": request.session.get("name"),
        "consultant_role": request.session.get("consultant_role"),
        "client": request.session.get("client"),
    }

def get_username_for_audit(request: Request, db: Optional[Session] = None) -> Optional[str]:
    """
    Return the display name for 'action_by', preferring `users.name`.
    Fallback order: session.name → session.email → session.username → DB.name → DB.email → DB.username.
    """
    # 1) From session (what login stored)
    u = get_user_safe_from_session(request)
    if u:
        return u.get("name") or u.get("email") or u.get("username")

    # 2) DB fallback, if available
    if db is not None:
        uid = request.session.get("user_id")
        if uid:
            user = db.get(User, uid)
            if user:
                return (
                    getattr(user, "name", None)
                    or getattr(user, "email", None)
                    or getattr(user, "username", None)
                )
    return None

# ---------------------------
# Strict deps (require auth)
# ---------------------------
def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    uid = request.session.get("user_id")
    if not uid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    user = db.get(User, uid)
    if not user:
        request.session.clear()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    return user

def get_current_user_or_none(request: Request, db: Session = Depends(get_db)) -> User | None:
    uid = request.session.get("user_id")
    if not uid:
        return None
    return db.get(User, uid)

def get_current_user_dev_fallback(request: Request, db: Session = Depends(get_db)) -> User:
    uid = request.session.get("user_id")
    if uid:
        user = db.get(User, uid)
        if user:
            return user
    user = db.query(User).filter(User.email == "consultant@example.com").first()
    if user:
        return user
    user = db.query(User).filter(User.email == "contractor@example.com").first()
    if user:
        return user
    user = User(email="contractor@example.com", role="CONTRACTOR")
    db.add(user); db.commit(); db.refresh(user)
    return user

# ---------------------------
# Role guards
# ---------------------------
def get_current_consultant(user: User = Depends(get_current_user)) -> User:
    role = (user.role or "").upper()
    if role != "CONSULTANT":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)
    return user

def get_current_contractor(user: User = Depends(get_current_user)) -> User:
    role = (user.role or "").upper()
    if role != "CONTRACTOR":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)
    return user


