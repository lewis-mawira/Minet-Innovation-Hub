"""fal.ai video generation (optional, potentially billable). Separate from OpenMAIC.

Queue API (fal docs, verified 2026-11-30):
  POST https://queue.fal.run/{endpoint_id}           Authorization: Key <FAL_API_KEY>
     -> {request_id, status_url, response_url, cancel_url, queue_position}
  GET  {status_url}     -> {"status": "IN_QUEUE" | "IN_PROGRESS" | "COMPLETED", ...}
  GET  {response_url}   -> model output; Wan 3.0: {"video": {"url": ...}, "duration", "seed"}
  PUT  {cancel_url}
The status/response URLs must be the ones returned by submit (hand-built ones can 405).
Media URLs expire per the account's media-expiration setting, so Minet downloads the
video immediately and never serves fal URLs to employees.

Pricing (Wan 3.0 text-to-video model page): per second of video, $0.05 at 480p, $0.10 at
720p, $0.20 at 1080p. "Pricing is subject to change." Estimates only.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

from .. import config

QUEUE = "https://queue.fal.run"
SANDBOX_URL = "https://fal.ai/models/alibaba/wan-3.0/text-to-video"
PRICE_PER_SECOND = {"480p": 0.05, "720p": 0.10, "1080p": 0.20}
ALLOWED_HOSTS = {"queue.fal.run", "fal.media", "v3.fal.media", "v2.fal.media", "fal.run"}


def settings() -> dict:
    return {
        "enabled": config._flag("FAL_VIDEO_ENABLED", False),
        "configured": bool(os.getenv("FAL_API_KEY")),
        "model": os.getenv("FAL_VIDEO_MODEL") or "alibaba/wan-3.0/text-to-video",
        "max_seconds": config._int("FAL_MAX_VIDEO_SECONDS", 5),
        "max_per_course": config._int("FAL_MAX_VIDEO_GENERATIONS_PER_COURSE", 3),
        "daily_limit_usd": float(os.getenv("FAL_DAILY_SPEND_LIMIT_USD") or 0),
        "require_approval": config._flag("FAL_REQUIRE_ADMIN_APPROVAL", True),
        "default_resolution": os.getenv("FAL_VIDEO_RESOLUTION") or "480p",
        "prices": PRICE_PER_SECOND,
        "sandbox_url": SANDBOX_URL,
    }


def estimate_cost(seconds: int, resolution: str) -> float:
    return round(PRICE_PER_SECOND.get(resolution, PRICE_PER_SECOND["1080p"]) * seconds, 2)


class FalError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


@dataclass
class Submitted:
    request_id: str
    status_url: str
    response_url: str
    cancel_url: str | None


def _host_ok(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in ALLOWED_HOSTS or host.endswith(".fal.media") or host.endswith(".fal.run")


class FalClient:
    def __init__(self, api_key: str | None = None, timeout: int = 60):
        self.api_key = api_key or os.getenv("FAL_API_KEY") or ""
        self.timeout = timeout
        if not self.api_key:
            raise FalError("FAL_API_KEY is not set.")

    def _call(self, method: str, url: str, **kwargs) -> httpx.Response:
        if not _host_ok(url):
            raise FalError(f"Refusing to call a non-fal URL: {url}")
        headers = {"Authorization": f"Key {self.api_key}", **kwargs.pop("headers", {})}
        try:
            with httpx.Client(timeout=self.timeout) as http:
                response = http.request(method, url, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise FalError(f"Cannot reach fal.ai: {exc}", retryable=True) from exc
        if response.status_code in (401, 403):
            # Show fal's own reason: a 403 is often the account (e.g. no balance), not the key.
            try:
                reason = response.json().get("detail") or response.text
            except ValueError:
                reason = response.text
            what = "rejected the API key" if response.status_code == 401 else "refused the request"
            raise FalError(f"fal.ai {what} ({response.status_code}): {str(reason)[:300]}")
        if response.status_code == 429:
            raise FalError("fal.ai rate limit reached; will try again.", retryable=True)
        if response.status_code >= 500:
            raise FalError(f"fal.ai error {response.status_code}.", retryable=True)
        return response

    def submit(self, model: str, payload: dict) -> Submitted:
        r = self._call("POST", f"{QUEUE}/{model}", json=payload)
        if r.status_code >= 400:
            raise FalError(f"fal.ai refused the request ({r.status_code}): {r.text[:300]}")
        d = r.json()
        if not d.get("request_id") or not d.get("status_url") or not d.get("response_url"):
            raise FalError(f"Unexpected submit response from fal.ai: {str(d)[:300]}")
        return Submitted(d["request_id"], d["status_url"], d["response_url"], d.get("cancel_url"))

    def status(self, status_url: str) -> dict:
        r = self._call("GET", status_url)
        if r.status_code == 404:
            raise FalError("fal.ai no longer knows this request.")
        return r.json()

    def result(self, response_url: str) -> dict:
        r = self._call("GET", response_url)
        if r.status_code >= 400:
            raise FalError(f"fal.ai result error ({r.status_code}): {r.text[:300]}")
        return r.json()

    def cancel(self, cancel_url: str) -> None:
        self._call("PUT", cancel_url)

    def download(self, url: str, max_bytes: int = 300 * 1024 * 1024) -> bytes:
        if not _host_ok(url):
            raise FalError(f"Refusing to download from a non-fal host: {url}")
        try:
            with httpx.Client(timeout=300, follow_redirects=True) as http:
                with http.stream("GET", url) as r:
                    if r.status_code >= 400:
                        raise FalError(f"Video download failed ({r.status_code}); the link may "
                                       "have expired.")
                    chunks, size = [], 0
                    for chunk in r.iter_bytes():
                        size += len(chunk)
                        if size > max_bytes:
                            raise FalError("The generated video is unexpectedly large.")
                        chunks.append(chunk)
            return b"".join(chunks)
        except httpx.HTTPError as exc:
            raise FalError(f"Video download failed: {exc}", retryable=True) from exc
