import logging
import os

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import (activity, admin, auth, challenges, home, ideas, knowledge, leaderboard, learning,
                      lms_admin, lms_analytics, lms_assessments, lms_assets, lms_catalog,
                      lms_certificates, reference, search)
from .security import get_current_user

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)-7s %(name)s  %(message)s")

app = FastAPI(title="Minet Innovation Hub API", version="0.3.0")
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
