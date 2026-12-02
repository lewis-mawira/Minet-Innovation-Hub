"""Illustrations for hard concepts.

Not every lesson needs a picture. A text model first decides whether this lesson explains
something a picture would genuinely clarify (a process, a relationship, a flow, a worked
comparison) and, only then, drafts an image prompt. An image is then either generated with
Gemini (billable, approved by an administrator) or uploaded. It becomes an `image` block in
the lesson and a frame in the narrated video, and is marked for human review because AI
pictures can be wrong.
"""
from __future__ import annotations

import io

from sqlalchemy.orm import Session

from ..importer.sanitize import strip_to_text
from ..lms_models import ContentBlock, Lesson, MediaAsset
from ..quality import llm
from .narration import lesson_blocks, paragraphs_of, script_block

STYLE = ("Clean flat educational illustration for a corporate insurance training course, "
         "white background, simple shapes, red and dark navy accents. Absolutely no text, "
         "letters, numbers, labels or logos anywhere in the image.")
MAX_IMAGE_BYTES = 15 * 1024 * 1024

SYSTEM = (
    "You decide whether a training lesson needs an illustration. Say needed=true ONLY when a "
    "picture would make a genuinely hard concept easier to understand: a process or flow, how "
    "parties relate, how money or risk moves, a cause-and-effect chain, or a comparison. Say "
    "needed=false for introductions, objectives, definitions that are already clear, lists, "
    "quizzes and summaries. Image models cannot draw readable text, so the scene must be "
    "understandable without any words. Use only what the lesson says. Reply with JSON only: "
    "{\"needed\": boolean, \"reason\": string (one sentence), \"concept\": string, "
    "\"scene\": string (what to draw), \"caption\": string (under 20 words)}")


def lesson_text(db: Session, lesson: Lesson) -> str:
    blocks = lesson_blocks(db, lesson.id)
    slides = [strip_to_text((b.data or {}).get("html") or (b.data or {}).get("text") or "")
              for b in blocks if b.block_type in ("rich_text", "slide")]
    script = " ".join(paragraphs_of(script_block(blocks)))
    return f"Lesson title: {lesson.title}\n\nSlides:\n{chr(10).join(slides)[:5000]}\n\nNarration:\n{script[:6000]}"


def has_illustration(db: Session, lesson_id: int) -> bool:
    return any(b.block_type == "image" and (b.data or {}).get("illustration")
               for b in lesson_blocks(db, lesson_id))


def suggest(db: Session, lesson: Lesson) -> dict:
    reply = llm.ask_json(SYSTEM, lesson_text(db, lesson), timeout=180)
    if not isinstance(reply, dict):
        raise llm.ReviewModelError("The review model returned an unexpected answer.")
    needed = reply.get("needed") is True
    scene = str(reply.get("scene") or "").strip()
    return {"needed": needed and bool(scene), "reason": str(reply.get("reason") or "")[:300],
            "concept": str(reply.get("concept") or "")[:200],
            "caption": str(reply.get("caption") or "")[:200],
            "prompt": f"{STYLE} Show: {scene}"[:1500] if scene else ""}


def validate_image(payload: bytes) -> tuple[str, str]:
    """(extension, mime) of a real PNG, JPEG or WebP image."""
    from PIL import Image, UnidentifiedImageError
    if not payload or len(payload) > MAX_IMAGE_BYTES:
        raise ValueError("Images must be under 15 MB.")
    try:
        with Image.open(io.BytesIO(payload)) as img:
            img.verify()
            fmt = img.format
            width, height = img.size
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("The file is not a readable image.") from exc
    if fmt not in ("PNG", "JPEG", "WEBP"):
        raise ValueError("Use a PNG, JPEG or WebP image.")
    if width < 200 or height < 150:
        raise ValueError("The image is too small to show in a lesson.")
    return {"PNG": ("png", "image/png"), "JPEG": ("jpg", "image/jpeg"),
            "WEBP": ("webp", "image/webp")}[fmt]


def attach_image(db: Session, lesson: Lesson, asset: MediaAsset, *, caption: str,
                 source: str) -> ContentBlock:
    """Place the illustration right after the first slide (replacing an earlier one from
    the same source)."""
    blocks = lesson_blocks(db, lesson.id)
    for old in [b for b in blocks if b.block_type == "image" and (b.data or {}).get("illustration")
                and (b.data or {}).get("image_source") == source]:
        db.delete(old)
        blocks.remove(old)
    first_slide = next((i for i, b in enumerate(blocks)
                        if b.block_type in ("rich_text", "slide")), -1)
    caption = (caption or "").strip()[:200]
    block = ContentBlock(
        lesson_id=lesson.id, block_type="image", title="Illustration", position=0,
        asset_id=asset.id, needs_review=source == "gemini",
        import_note="AI-generated picture: check it is accurate." if source == "gemini" else None,
        data={"src": f"/api/lms/assets/{asset.id}", "asset_id": asset.id, "illustration": True,
              "image_source": source, "caption": caption, "alt": caption or lesson.title})
    db.add(block)
    for position, item in enumerate(blocks[:first_slide + 1] + [block] + blocks[first_slide + 1:]):
        item.position = position
    db.flush()
    return block

