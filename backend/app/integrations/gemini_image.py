"""Google Gemini image generation for lesson illustrations (optional, billable).

On the free tier Google gives image models a quota of 0 (verified 2026-11-30), so this
needs billing enabled on the key's Google project. Every image needs an administrator's
approval, and GEMINI_IMAGE_DAILY_LIMIT=0 blocks generation entirely.
"""
from __future__ import annotations

import base64
import os

import httpx

from .. import config

API = "https://generativelanguage.googleapis.com/v1beta/models"


def api_key() -> str:
    return os.getenv("GEMINI_IMAGE_API_KEY") or ""


def settings() -> dict:
    return {
        "enabled": config._flag("GEMINI_IMAGE_ENABLED", False),
        "configured": bool(api_key()),
        "model": os.getenv("GEMINI_IMAGE_MODEL") or "gemini-3.1-flash-lite-image",
        "daily_limit": config._int("GEMINI_IMAGE_DAILY_LIMIT", 0),
        # An estimate for the approval screen. Check Google's current price list.
        "price_usd": float(os.getenv("GEMINI_IMAGE_PRICE_USD") or 0.034),
    }


class GeminiImageError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


def generate(prompt: str) -> tuple[bytes, str]:
    """(image bytes, mime type)"""
    if not api_key():
        raise GeminiImageError("GEMINI_IMAGE_API_KEY is not set.")
    model = settings()["model"]
    try:
        r = httpx.post(f"{API}/{model}:generateContent", timeout=180,
                       headers={"x-goog-api-key": api_key()},
                       json={"contents": [{"parts": [{"text": prompt}]}],
                             "generationConfig": {"responseModalities": ["IMAGE"]}})
    except httpx.HTTPError as exc:
        raise GeminiImageError(f"Cannot reach the picture service: {exc}", retryable=True) from exc
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code != 200:
        message = (data.get("error") or {}).get("message") or r.text[:300]
        if r.status_code == 429 and "limit: 0" in message:
            raise GeminiImageError(
                "The picture service has no image quota on its free tier. Enable billing on "
                "the image account, then try again.")
        raise GeminiImageError(f"The picture service refused the request ({r.status_code}): {message[:300]}",
                               retryable=r.status_code in (429, 500, 503))
    for part in ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts", []):
        inline = part.get("inlineData")
        if inline and inline.get("data"):
            return base64.b64decode(inline["data"]), inline.get("mimeType") or "image/png"
    raise GeminiImageError("No picture was returned (the description may have been refused).")
