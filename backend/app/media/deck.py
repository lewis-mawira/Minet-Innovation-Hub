"""The slides of a lesson video: one per narration passage.

Each passage of the narration has its own audio clip, so a slide changes exactly when the
voice moves on. The slides live with the narration script (`data["deck"]`). The review model
writes any that are missing; an administrator can rewrite any of them, and those are never
replaced.

Everything in the lesson's on-screen text reaches the slides, so learners need nothing but
the video: tables are shown as table slides, and any line the model leaves out is added to the
slide that talks about it. More than five bullets, or a table, continue on a further screen.

An entry is {for, heading, points, table, picture, by, source}:
  for      the narration passage it belongs to
  by       "admin" (kept), "ai" (redrafted if its passage or the lesson text changes) or
           "basic" (made without the model; retried at the next build)
  table    rows of cells (first row = column titles), shown as its own screen, or None
  picture  asset id of a lesson picture shown on this slide, if any
"""
from __future__ import annotations

import hashlib
import html
import json
import logging
import re

from sqlalchemy.orm import Session

from ..importer.sanitize import strip_to_text
from ..lms_models import ContentBlock, Lesson
from ..quality import llm
from .narration import lesson_blocks, paragraphs_of, script_block

log = logging.getLogger("minet.media.deck")

MAX_POINTS, MAX_POINT_CHARS, MAX_HEADING_CHARS = 10, 150, 90
POINTS_PER_SCREEN, ROWS_PER_SCREEN = 5, 7                 # rows include the column titles
MAX_ROWS, MAX_COLUMNS, MAX_CELL_CHARS = 30, 6, 200
VERSION = "2"                     # change to have the model's slides written again

SYSTEM = (
    "You write the slides of a narrated corporate training video. The narration is split into "
    "numbered passages. Each passage gets exactly one slide, on screen while it is spoken. For "
    "every passage number you are asked for, write:\n"
    "- heading: 3 to 8 words naming what THAT passage is about (neighbouring slides need "
    "different headings; never just repeat the lesson title)\n"
    "- points: 3 to 5 bullets, each at most 16 words, giving the ideas, steps, figures and "
    "examples of THAT passage in the order they are spoken\n"
    "The slides are all the learner sees, so every fact in the on-screen lesson text must be in "
    "a bullet on the slide whose passage discusses it. Tables are shown on their own slides: do "
    "not copy them out cell by cell.\n"
    "Use only facts found in the passage or the on-screen lesson text; add nothing. Leave out "
    "greetings and phrases like 'next we will'. Plain text, no markdown. Reply with JSON only: "
    "{\"slides\": [{\"index\": number, \"heading\": string, \"points\": [string]}]}")


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def source_digest(blocks: list[ContentBlock]) -> str:
    return _digest(VERSION + lesson_text(blocks))


def lesson_text(blocks: list[ContentBlock]) -> str:
    return "\n".join(strip_to_text((b.data or {}).get("html") or (b.data or {}).get("text") or "")
                     for b in blocks if b.block_type in ("rich_text", "slide"))


def lesson_content(blocks: list[ContentBlock]) -> tuple[list[str], list[list[list[str]]]]:
    """The on-screen text as separate lines, and its tables."""
    def text_of(markup: str) -> str:
        return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())

    lines: list[str] = []
    tables: list[list[list[str]]] = []
    for block in blocks:
        if block.block_type not in ("rich_text", "slide"):
            continue
        data = block.data or {}
        markup = data.get("html") or "".join(
            f"<p>{html.escape(x)}</p>" for x in str(data.get("text") or "").split("\n"))
        for table in re.findall(r"<table.*?</table>", markup, flags=re.S | re.I):
            rows = [[text_of(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, flags=re.S | re.I)]
                    for row in re.findall(r"<tr.*?</tr>", table, flags=re.S | re.I)]
            rows = clean_table([r for r in rows if any(r)])
            if rows:
                tables.append(rows)
        rest = re.sub(r"<table.*?</table>", "\n", markup, flags=re.S | re.I)
        rest = re.sub(r"</(p|li|h[1-6]|div)>|<br\s*/?>", "\n", rest, flags=re.I)
        found = [text_of(x) for x in rest.split("\n")]
        found = [x for x in found if x]
        # The first line is the block's own title. A short label belongs to the line after it.
        label = ""
        for number, line in enumerate(found):
            if number == 0 and len(found) > 1 and len(line.split()) <= 8:
                continue
            if len(line.split()) <= 3 and not re.search(r"\d|[.!?]$", line):
                label = line.rstrip(":")
                continue
            lines.append(f"{label}: {line}" if label else line)
            label = ""
    return lines, tables


def clean_table(rows) -> list[list[str]]:
    rows = [[" ".join(str(c).split())[:MAX_CELL_CHARS] for c in row][:MAX_COLUMNS]
            for row in (rows or [])]
    rows = [r for r in rows if any(r)][:MAX_ROWS]
    width = max((len(r) for r in rows), default=0)
    return [r + [""] * (width - len(r)) for r in rows]


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z]{3,}|\d+", text.lower())}


def _table_key(rows: list[list[str]]) -> str:
    return _digest(json.dumps(rows, ensure_ascii=False))


def _shown_words(slides: list[dict]) -> set[str]:
    return _words(" ".join(
        " ".join([s["heading"] if s["by"] != "basic" else "", *s["points"],
                  *(c for row in s.get("table") or [] for c in row)]) for s in slides))


def _best_slide(slides: list[dict], text: str, allowed: list[int]) -> int:
    wanted = _words(text)
    return max(allowed, key=lambda i: (len(wanted & _words(
        f"{slides[i]['for']} {slides[i]['heading']}")), -i))


def _complete(slides: list[dict], blocks: list[ContentBlock], seen: set[str]) -> None:
    """Add any lesson table or line that no slide shows. `seen` holds what an administrator
    had in front of them when they last saved: anything left out then stays out."""
    if not slides:
        return
    lines, tables = lesson_content(blocks)
    present = {_table_key(s["table"]) for s in slides if s.get("table")}
    for table in tables:
        key = _table_key(table)
        if key in present or key in seen:
            continue
        free = [i for i, s in enumerate(slides) if not s.get("table")]
        if free:
            cells = " ".join(c for row in table for c in row)
            # A passage that talks about "the table" or a comparison is where it belongs.
            talking = [i for i in free if re.search(r"table|compar|side by side|column",
                       f"{slides[i]['for']} {slides[i]['heading']}", re.I)]
            i = _best_slide(slides, cells, talking or free)
            points = slides[i]["points"]
            if slides[i]["by"] != "admin":       # do not repeat the table's rows as bullets
                known = _words(cells)
                points = [p for p in points
                          if not _words(p) or len(_words(p) & known) / len(_words(p)) < 0.75]
            slides[i] = {**slides[i], "table": table, "points": points}
    for line in lines:
        words = _words(line)
        if not words or _digest(line) in seen or not re.search(r"[A-Za-z]{3}", line):
            continue                      # a lone number is a label, not something to say
        if len(words & _shown_words(slides)) / len(words) >= 0.7:
            continue
        free = [i for i, s in enumerate(slides) if len(s["points"]) < MAX_POINTS]
        if free:
            i = _best_slide(slides, line, free)
            slides[i] = {**slides[i], "points": [*slides[i]["points"], clean("", [line])[1][0]]}


def picture_blocks(blocks: list[ContentBlock]) -> list[ContentBlock]:
    return [b for b in blocks if b.block_type in ("image", "diagram") and (b.data or {}).get("asset_id")]


def stored(blocks: list[ContentBlock]) -> dict:
    script = script_block(blocks)
    return ((script.data or {}).get("deck") or {}) if script else {}


def clean(heading: str, points: list) -> tuple[str, list[str]]:
    def tidy(value: str, limit: int) -> str:
        value = " ".join(str(value).replace("**", "").split()).lstrip("•-* ").strip()
        return value if len(value) <= limit else value[:limit - 1].rsplit(" ", 1)[0] + "…"

    cleaned = [tidy(p, MAX_POINT_CHARS) for p in points or []]
    return tidy(heading or "", MAX_HEADING_CHARS), [p for p in cleaned if p][:MAX_POINTS]


def basic_slide(paragraph: str, title: str) -> dict:
    """A plain slide from the passage's own sentences, for when the model is unavailable."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", paragraph) if len(s.split()) > 2]
    heading, points = clean(title, [s.rstrip(".") for s in sentences[:3]])
    return {"for": paragraph, "heading": heading, "points": points, "table": None,
            "picture": None, "by": "basic"}


def align(entries: list[dict], paragraphs: list[str], source: str) -> list[dict | None]:
    """The stored slide that still fits each passage; None where one must be written."""
    free = list(range(len(entries)))
    result: list[dict | None] = [None] * len(paragraphs)

    def usable(entry: dict) -> bool:
        return entry.get("by") == "admin" or (entry.get("by") == "ai" and entry.get("source") == source)

    for i, paragraph in enumerate(paragraphs):
        match = next((n for n in free if entries[n].get("for") == paragraph), None)
        if match is not None:
            free.remove(match)
            if usable(entries[match]):
                result[i] = dict(entries[match])
    # A reworded passage keeps the slide an administrator wrote for it.
    if len(entries) == len(paragraphs):
        for i, paragraph in enumerate(paragraphs):
            if result[i] is None and i in free and entries[i].get("by") == "admin":
                free.remove(i)
                result[i] = {**entries[i], "for": paragraph}
    return result


def _place_pictures(slides: list[dict], blocks: list[ContentBlock], placed: set[int]) -> None:
    """Put each lesson picture on the slide that talks about it most. `placed` holds the
    pictures an administrator has already decided about (shown or left out)."""
    available = {int(b.data["asset_id"]): b for b in picture_blocks(blocks)}
    for slide in slides:
        if slide.get("picture") and int(slide["picture"]) not in available:
            slide["picture"] = None
    used = {int(s["picture"]) for s in slides if s.get("picture")}

    def words(text: str) -> set[str]:
        return {w for w in re.findall(r"[a-z]{4,}", text.lower())}

    for asset_id, block in available.items():
        if asset_id in used or asset_id in placed:
            continue
        wanted = words(f"{(block.data or {}).get('caption') or ''} {block.title or ''}")
        empty = [i for i, s in enumerate(slides) if not s.get("picture")]
        if not empty:
            return
        best = max(empty, key=lambda i: (len(wanted & words(
            f"{slides[i]['for']} {slides[i]['heading']}")), i == 1, -i))
        slides[best]["picture"] = asset_id


def current(blocks: list[ContentBlock], title: str) -> list[dict]:
    """One slide per narration passage, as the next video will show them. No model calls."""
    paragraphs = paragraphs_of(script_block(blocks))
    deck = stored(blocks)
    aligned = align(deck.get("slides") or [], paragraphs, source_digest(blocks))
    slides = [entry or basic_slide(p, title) for entry, p in zip(aligned, paragraphs)]
    _complete(slides, blocks, set(deck.get("seen") or []))
    _place_pictures(slides, blocks, set(deck.get("placed") or []))
    return slides


def fingerprint(blocks: list[ContentBlock], title: str) -> str:
    """What the slides show, for telling whether the video is up to date."""
    slides = current(blocks, title)
    parts = [["" if s["by"] == "basic" else s["heading"], s["points"], s.get("picture"),
              s.get("table")] for s in slides]
    if any(s["by"] != "admin" for s in slides):       # those are redrawn from the lesson text
        parts.append(lesson_text(blocks))
    return json.dumps(parts, ensure_ascii=False)


def draft(paragraphs: list[str], wanted: list[int], *, title: str, on_screen: str) -> dict[int, dict]:
    """Slides from the review model for the passages in `wanted` (0-based)."""
    numbered = "\n".join(f"[{i + 1}] {p}" for i, p in enumerate(paragraphs))
    reply = llm.ask_json(SYSTEM, f"Lesson title: {title}\n\nOn-screen lesson text:\n{on_screen[:5000]}"
                                 f"\n\nNarration passages:\n{numbered[:30000]}\n\nWrite the slides "
                                 f"for passages: {', '.join(str(i + 1) for i in wanted)}")
    rows = reply.get("slides") if isinstance(reply, dict) else reply
    out: dict[int, dict] = {}
    for row in rows if isinstance(rows, list) else []:
        try:
            i = int(row["index"]) - 1
            heading, points = clean(row.get("heading"), row.get("points"))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if i not in wanted or not heading:
            continue
        # A figure that appears nowhere in the source was made up: drop that bullet.
        known = f"{paragraphs[i]} {on_screen}".replace(",", "")
        points = [p for p in points if all(
            n in known for n in re.findall(r"\d{2,}(?:\.\d+)?|\d+(?:\.\d+)?%", p.replace(",", "")))]
        out[i] = {"heading": heading, "points": points}
    return out


def draft_topic(title: str, paragraphs: list[str], blocks: list) -> list[dict]:
    """Slides for one topic of an AI course, before any lesson exists: one per narration
    passage, written by the review model (plain ones if it is unavailable), with the
    topic's tables and any on-screen line the model left out added."""
    slides = [basic_slide(p, title) for p in paragraphs]
    if slides and llm.configured():
        try:
            for i, slide in draft(paragraphs, list(range(len(paragraphs))), title=title,
                                  on_screen=lesson_text(blocks)).items():
                slides[i] = {"for": paragraphs[i], **slide, "table": None, "picture": None,
                             "by": "ai"}
        except llm.ReviewModelError as exc:
            log.warning("Slides for '%s' not written by the model: %s", title, exc)
    _complete(slides, blocks, set())
    return slides


def prepare(db: Session, lesson: Lesson) -> None:
    """Write any missing slides and save the deck, just before a video is built."""
    blocks = lesson_blocks(db, lesson.id)
    paragraphs = paragraphs_of(script_block(blocks))
    if not paragraphs:
        return
    source = source_digest(blocks)
    aligned = align(stored(blocks).get("slides") or [], paragraphs, source)
    wanted = [i for i, entry in enumerate(aligned) if entry is None]
    written: dict[str, dict] = {}
    if wanted and llm.configured():
        try:
            for i, slide in draft(paragraphs, wanted, title=lesson.title,
                                  on_screen=lesson_text(blocks)).items():
                written[paragraphs[i]] = slide
        except llm.ReviewModelError as exc:
            log.warning("Lesson %s: slides not written by the model: %s", lesson.id, exc)
    # The model takes a while: read afresh so an edit saved meanwhile is not overwritten.
    db.commit()
    db.expire_all()
    blocks = lesson_blocks(db, lesson.id)
    script = script_block(blocks)
    if not script:
        return
    paragraphs = paragraphs_of(script)
    deck = stored(blocks)
    aligned = align(deck.get("slides") or [], paragraphs, source_digest(blocks))
    slides = []
    for paragraph, entry in zip(paragraphs, aligned):
        if entry is None and paragraph in written and source_digest(blocks) == source:
            entry = {"for": paragraph, **written[paragraph], "table": None, "picture": None,
                     "by": "ai",
                     "source": source}
        slides.append(entry or basic_slide(paragraph, lesson.title))
    seen = set(deck.get("seen") or [])
    _complete(slides, blocks, seen)
    placed = set(deck.get("placed") or [])
    _place_pictures(slides, blocks, placed)
    script.data = {**script.data, "deck": {"slides": slides, "placed": sorted(placed),
                                           "seen": sorted(seen)}}
    db.commit()


def save(db: Session, lesson: Lesson, edited: list[dict]) -> None:
    """Store an administrator's slides. `edited` items: heading, points, table, narration, picture.
    The narration script must already have been saved from the same list."""
    blocks = lesson_blocks(db, lesson.id)
    script = script_block(blocks)
    source = source_digest(blocks)
    previous = {e.get("for"): e for e in stored(blocks).get("slides") or []}
    available = {int(b.data["asset_id"]) for b in picture_blocks(blocks)}
    slides = []
    for item in edited:
        paragraph = " ".join(item["narration"].split())
        heading, points = clean(item["heading"], item["points"])
        picture = item.get("picture") if item.get("picture") in available else None
        table = clean_table(item.get("table")) or None
        old = previous.get(paragraph)
        untouched = old and (old.get("heading"), old.get("points"), old.get("table"),
                             old.get("picture")) == (heading, points, table, picture)
        slides.append(dict(old) if untouched else {
            "for": paragraph, "heading": heading, "points": points, "table": table,
            "picture": picture,
            "by": "admin", "source": source})
    lines, tables = lesson_content(blocks)
    seen = sorted({_digest(x) for x in lines} | {_table_key(t) for t in tables})
    script.data = {**script.data, "deck": {"slides": slides, "placed": sorted(available),
                                           "seen": seen}}
    db.flush()
