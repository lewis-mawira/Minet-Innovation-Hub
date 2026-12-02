"""Does the lesson video still match the lesson?

When a video is built it records a fingerprint of what went into it. Any later edit to the
title, slide text, pictures or narration changes the fingerprint, and the video is updated
automatically (`jobs.auto_rebuild`). If that cannot run, the lesson shows it is out of date.
"""
from __future__ import annotations

import hashlib

from sqlalchemy.orm import Session

from ..importer.sanitize import strip_to_text
from ..lms_models import ContentBlock, Course, CourseModule, Lesson
from . import deck
from .narration import (clip_voice, course_voice, is_clip, lesson_blocks, paragraphs_of,
                        script_block)

LABELS = {"title": "lesson title", "slides": "slide text", "pictures": "pictures",
          "script": "narration", "voice": "narrator voice"}


def _digest(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


def signature(lesson: Lesson, blocks: list[ContentBlock]) -> dict[str, str]:
    slides = [strip_to_text((b.data or {}).get("html") or (b.data or {}).get("text") or "")
              for b in blocks if b.block_type in ("rich_text", "slide")]
    pictures = [f"{(b.data or {}).get('asset_id')}|{(b.data or {}).get('caption') or ''}"
                for b in blocks if b.block_type in ("image", "diagram")]
    if deck.stored(blocks):
        slides = [deck.fingerprint(blocks, lesson.title)]
    return {"title": _digest(lesson.title), "slides": _digest(*slides),
            "pictures": _digest(*pictures),
            "script": _digest(*paragraphs_of(script_block(blocks)))}


def lesson_voice(db: Session, lesson: Lesson) -> str:
    """The voice the lesson's course should be narrated in."""
    module = db.get(CourseModule, lesson.module_id)
    return course_voice(db.get(Course, module.course_id) if module else None)


def wrong_voice(blocks: list[ContentBlock], voice: str) -> bool:
    return bool(script_block(blocks)) and any(
        is_clip(b) and clip_voice(b) != voice for b in blocks)


def voice_pending(blocks: list[ContentBlock], voice: str) -> bool:
    """The audio has to be recorded again: other words, or another narrator."""
    return words_pending(blocks) or wrong_voice(blocks, voice)


def words_pending(blocks: list[ContentBlock]) -> bool:
    """The script was edited and the audio still says the old words."""
    script = script_block(blocks)
    if not script:
        return False
    spoken = (script.data or {}).get("spoken")
    if spoken is None:               # imported and never edited: audio matches the script
        return False
    has_audio = any(is_clip(b) for b in blocks)
    return paragraphs_of(script) != spoken or not has_audio


def built_video(blocks: list[ContentBlock]) -> ContentBlock | None:
    return next((b for b in blocks if b.block_type == "video"
                 and (b.data or {}).get("video_source") == "ffmpeg"), None)


def outdated_reasons(lesson: Lesson, blocks: list[ContentBlock], voice: str) -> list[str]:
    """What changed since the narrated video was made. Empty = up to date, or no video."""
    video = built_video(blocks)
    if not video:
        return []
    built = (video.data or {}).get("built_from") or {}
    now = signature(lesson, blocks)
    changed = [key for key in LABELS if key in built and built[key] != now[key]]
    if words_pending(blocks) and "script" not in changed:
        changed.append("script")
    if wrong_voice(blocks, voice):
        changed.append("voice")
    return [LABELS[key] for key in LABELS if key in changed]


def for_lesson(db: Session, lesson: Lesson) -> list[str]:
    return outdated_reasons(lesson, lesson_blocks(db, lesson.id), lesson_voice(db, lesson))
