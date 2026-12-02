import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select

from .routers import (activity, admin, auth, challenges, home, ideas, knowledge, leaderboard, learning,
                      lms_admin, lms_analytics, lms_assessments, lms_assets, lms_catalog,
                      lms_certificates, reference, search)
from .db import SessionLocal
from .models import User
from .security import ROLES, get_current_user

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)-7s %(name)s  %(message)s")

@asynccontextmanager
async def lifespan(_: FastAPI):
    """Warn at startup about people whose role gives them no access (never blocks startup)."""
    try:
        with SessionLocal() as db:
            rows = db.execute(select(User.role, func.count()).group_by(User.role)).all()
        unknown = {role: n for role, n in rows if role not in ROLES}
        if unknown:
            logging.getLogger("hub.startup").warning(
                "Accounts with unrecognised roles %s get no permissions (this is why an admin may not see the "
                "admin console). Run `python init_db.py` to convert the old 'admin'/'user' roles.", unknown)
    except Exception as exc:  # pragma: no cover - the database may simply not be ready yet
        logging.getLogger("hub.startup").warning("Startup check skipped: %s", exc)
    yield


app = FastAPI(title="Minet Innovation Hub API", version="0.3.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"status": "ok"}


# Public or self-protecting: sign in, sign out, change password.
app.include_router(auth.router)
# Innovation Hub: every route requires a signed-in user.
for module in (reference, home, challenges, ideas, learning, leaderboard, knowledge, search, activity):
    app.include_router(module.router, dependencies=[Depends(get_current_user)])
# Admin console (users, activity, ideas): Innovation Admin only, enforced inside the router.
app.include_router(admin.router)
# Academy (LMS). Every endpoint declares its own permission; the one deliberately public
# route is certificate verification (/api/lms/certificates/verify/{code}).
for module in (lms_catalog, lms_assessments, lms_certificates, lms_assets, lms_admin, lms_analytics):
    app.include_router(module.router)
