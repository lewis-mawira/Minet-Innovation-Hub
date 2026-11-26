from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..activity import client_ip, record
from ..db import get_db
from ..models import AuthSession, User
from ..security import (COOKIE_SECURE, LOCK_MINUTES, MAX_FAILED_ATTEMPTS, SESSION_COOKIE, SESSION_HOURS,
                        burn_password_check, create_session, get_session_user, hash_password,
                        password_problem, permissions_for, verify_password)
from ..serializers import user_out

router = APIRouter(prefix="/api/auth", tags=["auth"])


def me_payload(user: User) -> dict:
    return {**user_out(user), "permissions": permissions_for(user),
            "must_change_password": user.must_change_password}


class LoginIn(BaseModel):
    email: str = Field(max_length=160)
    password: str = Field(max_length=200)


@router.post("/login")
def login(payload: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    now = datetime.now()

    if not user or not user.is_active or not user.password_hash:
        burn_password_check(payload.password)
        note = " (inactive account)" if user and not user.is_active else ""
        record(db, request, None, "auth.login_failed", f"Failed sign-in for {email}{note}", actor_email=email)
        db.commit()
        raise HTTPException(401, "Incorrect email or password.")

    if user.locked_until and user.locked_until > now:
        minutes = max(1, int((user.locked_until - now).total_seconds() // 60) + 1)
        record(db, request, user, "auth.login_blocked", "Sign-in blocked: account temporarily locked")
        db.commit()
        raise HTTPException(429, f"Too many attempts. Try again in {minutes} minutes.")

    if not verify_password(payload.password, user.password_hash):
        user.failed_attempts += 1
        record(db, request, user, "auth.login_failed", "Failed sign-in: wrong password")
        if user.failed_attempts >= MAX_FAILED_ATTEMPTS:
            user.failed_attempts = 0
            user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
            record(db, request, user, "auth.locked", f"Account locked for {LOCK_MINUTES} minutes after repeated failures")
        db.commit()
        raise HTTPException(401, "Incorrect email or password.")

    user.failed_attempts, user.locked_until, user.last_login_at = 0, None, now
    token = create_session(db, user, client_ip(request))
    record(db, request, user, "auth.login", "Signed in")
    db.commit()
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax", secure=COOKIE_SECURE,
                        max_age=SESSION_HOURS * 3600, path="/")
    return me_payload(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db),
           user: User = Depends(get_session_user)):
    request.state.session.revoked = True
    record(db, request, user, "auth.logout", "Signed out")
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me")
def me(user: User = Depends(get_session_user)):
    return me_payload(user)


class PasswordIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


@router.post("/change-password")
def change_password(payload: PasswordIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(get_session_user)):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(422, {"errors": {"current_password": "Your current password is not correct."}})
    problem = password_problem(payload.new_password)
    if problem:
        raise HTTPException(422, {"errors": {"new_password": problem}})
    if payload.new_password == payload.current_password:
        raise HTTPException(422, {"errors": {"new_password": "Choose a password you have not used for this account."}})
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    for s in db.scalars(select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked.is_(False))):
        if s.id != request.state.session.id:
            s.revoked = True
    record(db, request, user, "auth.password_changed", "Changed their password")
    db.commit()
    return me_payload(user)
