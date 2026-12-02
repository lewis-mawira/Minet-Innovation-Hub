"""Authentication, sessions and role permissions.

Sign-in uses an email and password. Accounts are created by an Innovation Admin,
who shares a temporary password that must be changed at first sign-in. Sessions
are stored in the database and sent as an HttpOnly cookie.

Four roles, each a superset of the one before it (InnovationAdmin has everything):

  Employee         uses the Innovation Hub and takes courses in the Academy
  CourseAuthor     also creates and edits courses and assessments
  LearningAdmin    also publishes and archives courses, issues and revokes
                   certificates, and reads learning analytics
  InnovationAdmin  everything, including users, the activity log and all ideas

Permission checks are always enforced server side. Several LMS protections do
not depend on roles at all and apply to everyone: learners cannot see
unpublished courses, cannot read source materials, never receive correct
answers before submitting, and cannot write their own progress.
"""
import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import AuthSession, User

SESSION_COOKIE = "hub_session"
SESSION_HOURS = int(os.getenv("SESSION_HOURS", "12"))
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"  # set true behind HTTPS
MAX_FAILED_ATTEMPTS = 5
LOCK_MINUTES = 15
PBKDF2_ROUNDS = 600_000

# --- Permission vocabulary -------------------------------------------------

# Innovation Hub actions every signed-in person may take.
HUB_PERMISSIONS = {
    "idea:create", "idea:update", "idea:delete",
    "learning:progress", "mentor:request", "community:join",
}
LEARNER_PERMISSIONS = HUB_PERMISSIONS | {
    "course:view", "course:enrol", "assessment:attempt", "certificate:view",
}
AUTHOR_PERMISSIONS = LEARNER_PERMISSIONS | {
    "course:create", "course:edit", "course:material:upload", "course:generate",
    "course:import", "assessment:manage",
}
LEARNING_ADMIN_PERMISSIONS = AUTHOR_PERMISSIONS | {
    "course:publish", "course:archive", "certificate:issue", "certificate:revoke",
    "analytics:view", "engagement:manage",
}

ADMIN_ROLE = "InnovationAdmin"
DEFAULT_ROLE = "Employee"

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "Employee": LEARNER_PERMISSIONS,
    "CourseAuthor": AUTHOR_PERMISSIONS,
    "LearningAdmin": LEARNING_ADMIN_PERMISSIONS,
    ADMIN_ROLE: {"*", "admin:access"},
}
ROLES = tuple(ROLE_PERMISSIONS)

# Shown on the admin console when choosing a role for someone.
ROLE_INFO = [
    {"value": "Employee", "label": "Employee",
     "description": "Uses the Innovation Hub and takes courses."},
    {"value": "CourseAuthor", "label": "Course author",
     "description": "Also creates and edits courses and assessments."},
    {"value": "LearningAdmin", "label": "Learning admin",
     "description": "Also publishes courses, issues certificates and sees learning analytics."},
    {"value": "InnovationAdmin", "label": "Innovation admin",
     "description": "Everything, including users, the activity log and all ideas."},
]


# ---------- passwords ----------
def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), PBKDF2_ROUNDS).hex()
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt}${digest}"


def verify_password(password: str, stored: Optional[str]) -> bool:
    try:
        _, rounds, salt, digest = (stored or "").split("$")
        check = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(rounds)).hex()
        return hmac.compare_digest(check, digest)
    except ValueError:
        return False


_DUMMY_HASH = hash_password("not-a-real-password")  # keeps timing similar for unknown emails


def burn_password_check(password: str) -> None:
    verify_password(password, _DUMMY_HASH)


def generate_temp_password() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(12))
        if re.search(r"[a-z]", pw) and re.search(r"[A-Z]", pw) and re.search(r"\d", pw):
            return pw


def password_problem(password: str) -> Optional[str]:
    if len(password) < 10:
        return "Use at least 10 characters."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Include at least one letter and one number."
    return None


# ---------- sessions ----------
def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user: User, ip: Optional[str]) -> str:
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(token_hash=_hash_token(token), user_id=user.id, ip=ip,
                       expires_at=datetime.now() + timedelta(hours=SESSION_HOURS)))
    return token


def revoke_sessions(db: Session, user_id: int) -> None:
    for s in db.scalars(select(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked.is_(False))):
        s.revoked = True


def permissions_for(user: User) -> list[str]:
    return sorted(ROLE_PERMISSIONS.get(user.role, set()))


def has_permission(user: User, permission: str) -> bool:
    granted = ROLE_PERMISSIONS.get(user.role, set())
    return "*" in granted or permission in granted


# ---------- request dependencies ----------
def get_session_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Signed-in user, even if they still have to change a temporary password."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(401, "Not signed in")
    sess = db.scalar(select(AuthSession).where(AuthSession.token_hash == _hash_token(token)))
    if not sess or sess.revoked or sess.expires_at < datetime.now():
        raise HTTPException(401, "Your session has expired. Please sign in again.")
    user = db.get(User, sess.user_id)
    if not user or not user.is_active:
        raise HTTPException(401, "This account is not active.")
    request.state.session = sess
    return user


def get_current_user(user: User = Depends(get_session_user)) -> User:
    if user.must_change_password:
        raise HTTPException(403, "Please change your temporary password first.")
    return user


def require_permission(permission: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if not has_permission(user, permission):
            raise HTTPException(403, f"Missing permission: {permission}")
        return user
    return dependency


require_admin = require_permission("admin:access")
