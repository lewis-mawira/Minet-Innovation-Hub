import logging
import os
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config

from .routers import (challenges, engagement, home, ideas, knowledge, leaderboard, learning,
                      lms_admin, lms_analytics, lms_assessments, lms_assets, lms_media,
                      lms_catalog, lms_certificates, reference, search)

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)-7s %(name)s  %(message)s")

app = FastAPI(title="Minet Innovation Hub API (POC)", version="0.2.0")


def _allowed_origins() -> list[str]:
    """Where the website may be served from: local development, APP_BASE_URL and CORS_ORIGINS."""
    origins = {"http://localhost:5173", "http://127.0.0.1:5173"}
    base = urlparse(os.getenv("APP_BASE_URL", ""))
    if base.scheme and base.netloc:
        origins.add(f"{base.scheme}://{base.netloc}")
    origins |= {o.strip().rstrip("/") for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()}
    return sorted(origins)


app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_methods=["*"], allow_headers=["*"],
)
for module in (reference, home, challenges, ideas, learning, leaderboard, knowledge, search,
               lms_catalog, lms_assessments, lms_certificates, lms_assets,
               lms_admin, lms_analytics, lms_media, engagement):
    app.include_router(module.router)


def mount_website(application: FastAPI, dist: Path) -> None:
    """Serve the built website (npm run build in frontend/) from this same process, so hosting
    needs no separate web server. Call it after every API route is registered: those win."""
    application.mount("/assets", StaticFiles(directory=dist / "assets"), name="site-assets")

    @application.get("/{path:path}", include_in_schema=False)
    def website(path: str):
        if path == "api" or path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        target = (dist / path).resolve()
        if path and target.is_file() and dist.resolve() in target.parents:
            return FileResponse(target)
        # Any other address is a page of the app: the browser's router takes it from here.
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})


FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if config._flag("SERVE_FRONTEND", True) and (FRONTEND_DIST / "index.html").is_file():
    mount_website(app, FRONTEND_DIST)
