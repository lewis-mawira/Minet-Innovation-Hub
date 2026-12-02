"""Assemble a narrated lesson video with FFmpeg. Free: runs entirely on the server.

    intro card (course + lesson) -> slide frame(s) while the narration plays -> summary card

Narration clips are the lesson's own imported audio, in order. Captions come from the
lesson's narration script: one paragraph per clip when they line up (the importer writes
them that way), otherwise spread across the narration by word count. Captions are
returned as WebVTT (a switchable track in the player) and embedded in the MP4 as a
mov_text subtitle stream for downloads. Without narration, slides are shown silently with
captions of their own text.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..importer.sanitize import strip_to_text
from ..lms_models import ContentBlock, Course, Lesson, MediaAsset
from ..storage import get_storage
from . import deck
from .freshness import signature
from .narration import paragraphs_of, script_block
from .probe import FFMPEG, MediaInvalid, probe

W, H = 1280, 720
# The certificate's palette and proportions (reference/minet certificate):
# a red rule across the top, a wide left margin, the logo opposite it, a short red
# rule under the heading, and a thin footer rule over small grey labels.
RED, INK, MUTED, BG = (226, 26, 34), (15, 23, 42), (100, 116, 139), (255, 255, 255)
RULE, FAINT = (226, 232, 240), (248, 250, 252)
MARGIN, TOP_BAR = 104, 8
INTRO_S, OUTRO_S = 3.0, 4.0
LOGO_PATHS = [Path(__file__).resolve().parents[3] / "frontend" / "src" / "assets" / "minet-logo.png",
              Path(__file__).resolve().parents[3] / "reference" / "minet-logo-supplied.png"]
FONT_DIR = Path(__file__).resolve().parent / "fonts"
# The slides use the font bundled with Minet (Inter, the website's own font) so a video looks
# the same wherever it is built; system fonts are only a fallback if those files are missing.
BUNDLED = {"regular": str(FONT_DIR / "Inter-Regular.woff"), "light": str(FONT_DIR / "Inter-Regular.woff"),
           "bold": str(FONT_DIR / "Inter-SemiBold.woff")}
FONT_CANDIDATES = {
    "regular": [BUNDLED["regular"], "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
    "bold": [BUNDLED["bold"], "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    "light": [BUNDLED["light"], "C:/Windows/Fonts/segoeuil.ttf", "C:/Windows/Fonts/segoeui.ttf",
              "C:/Windows/Fonts/arial.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
}


class AssemblyError(RuntimeError):
    pass


@dataclass
class Assembled:
    mp4_path: Path
    vtt: str
    duration: float
    narrated: bool
    workdir: Path
    chapters: list
    built_from: dict
    covers: list                # ids of the lesson blocks a learner now sees in the video

    def cleanup(self) -> None:
        shutil.rmtree(self.workdir, ignore_errors=True)


def _font(weight: str, size: int):
    from PIL import ImageFont
    for path in FONT_CANDIDATES[weight]:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def _wrap(draw, text: str, font, width: int) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        words, line = para.split(), ""
        for word in words:
            trial = f"{line} {word}".strip()
            if draw.textlength(trial, font=font) <= width:
                line = trial
            else:
                if line:
                    lines.append(line)
                line = word
        if line:
            lines.append(line)
    return lines


def _logo(img) -> int:
    """The Minet logo at the top right, as on the certificate. Returns its bottom edge."""
    from PIL import Image
    for path in LOGO_PATHS:
        if not path.exists():
            continue
        try:
            with Image.open(path) as src:
                logo = src.convert("RGBA")
        except OSError:
            continue
        logo.thumbnail((210, 58))
        # The supplied file has a white background rather than transparency.
        mask = logo.split()[3] if logo.mode == "RGBA" and logo.getchannel("A").getextrema()[0] < 255 else None
        img.paste(logo, (W - MARGIN - logo.width, 46), mask)
        return 46 + logo.height
    return 46


def _spaced(d, xy, text: str, font, fill, tracking: float = 1.6) -> None:
    """Letter-spaced small caps, the certificate's label style."""
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + tracking


def _chrome(img, d, *, eyebrow: str, footer: str, kicker: str = "") -> None:
    d.rectangle([0, 0, W, TOP_BAR], fill=RED)
    bottom = _logo(img)
    if kicker:
        _spaced(d, (W - MARGIN - d.textlength(kicker, font=_font("regular", 13))
                    - 1.6 * len(kicker), bottom + 8), kicker, _font("regular", 13), MUTED)
    _spaced(d, (MARGIN, 52), eyebrow.upper()[:52], _font("bold", 15), MUTED, 2.0)
    d.line([MARGIN, H - 74, W - MARGIN, H - 74], fill=RULE, width=2)
    _spaced(d, (MARGIN, H - 58), footer.upper()[:96], _font("regular", 13), MUTED, 1.2)


def _title(d, text: str, y: int, *, size: int, colour=INK, rule: bool = True) -> int:
    font = _font("light" if size >= 48 else "bold", size)
    for line in _wrap(d, text, font, W - MARGIN * 2)[:3]:
        d.text((MARGIN, y), line, font=font, fill=colour)
        y += int(size * 1.22)
    if rule:
        y += 14
        d.rectangle([MARGIN, y, MARGIN + 92, y + 4], fill=RED)
        y += 26
    return y


def _cover(path: Path, *, course: str, title: str, position: str, footer: str) -> None:
    """The opening card, laid out like the certificate's hero."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    _chrome(img, d, eyebrow=course, footer=footer, kicker="KENYA \u2022 INNOVATION HUB")
    _spaced(d, (MARGIN, 214), "THIS LESSON COVERS", _font("bold", 15), MUTED, 2.0)
    y = _title(d, title, 250, size=58, colour=RED)
    if position:
        d.text((MARGIN, y + 4), position, font=_font("regular", 24), fill=MUTED)
    img.save(path)


def _frame(path: Path, *, eyebrow: str, title: str, body: list[str], footer: str,
           picture: Path | None = None, counter: str = "") -> None:
    """A content slide: heading, bullets and, optionally, a picture beside them."""
    from PIL import Image, ImageDraw, ImageOps
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    _chrome(img, d, eyebrow=eyebrow, footer=footer[:76] if counter else footer)
    if counter:
        font = _font("bold", 14)
        d.text((W - MARGIN - d.textlength(counter, font=font), H - 59), counter, font=font, fill=MUTED)
    y = _title(d, title, 136, size=42)
    width = W - MARGIN * 2
    if picture:
        with Image.open(picture) as src:
            art = ImageOps.exif_transpose(src).convert("RGBA")
        if body:
            box = (500, H - 100 - y)
            width -= box[0] + 36
        else:
            box = (width, H - 100 - y)
        art.thumbnail(box)
        left = W - MARGIN - art.width if body else MARGIN + (width - art.width) // 2
        img.paste(art, (left, y + max(0, (box[1] - art.height) // 2)), art)
    # The largest text size at which every bullet fits.
    for size in (30, 27, 24, 21, 19):
        font, line_h = _font("regular", size), int(size * 1.4)
        wrapped = [_wrap(d, item, font, width - 46) for item in body]
        if y + sum(line_h * len(w) + 16 for w in wrapped) <= H - 92:
            break
    for lines in wrapped:
        if y + line_h * len(lines) > H - 88:
            break
        d.ellipse([MARGIN + 2, y + line_h // 2 - 4, MARGIN + 12, y + line_h // 2 + 6], fill=RED)
        for line in lines:
            d.text((MARGIN + 32, y), line, font=font, fill=INK)
            y += line_h
        y += 16
    img.save(path)


def _table_frame(path: Path, *, eyebrow: str, title: str, rows: list[list[str]], footer: str,
                 counter: str = "") -> None:
    """A table slide: column titles on a tinted row, columns sized to their text."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    _chrome(img, d, eyebrow=eyebrow, footer=footer[:76] if counter else footer)
    if counter:
        font = _font("bold", 14)
        d.text((W - MARGIN - d.textlength(counter, font=font), H - 59), counter, font=font, fill=MUTED)
    top = _title(d, title, 136, size=36)
    width, columns = W - MARGIN * 2, len(rows[0])
    weight = [min(60, max(10, max(len(r[c]) for r in rows))) for c in range(columns)]
    widths = [int(width * w / sum(weight)) for w in weight]
    for size in (24, 21, 19, 17, 15, 13):
        line_h, pad = int(size * 1.35), max(6, size // 2)
        cells = [[_wrap(d, cell, _font("bold" if n == 0 else "regular", size), widths[c] - pad * 2)
                  for c, cell in enumerate(row)] for n, row in enumerate(rows)]
        heights = [max(1, max(len(x) for x in row)) * line_h + pad * 2 for row in cells]
        if top + sum(heights) <= H - 90:
            break
    y = top
    for n, row in enumerate(cells):
        if y + heights[n] > H - 78:
            break
        if n == 0:
            d.rectangle([MARGIN, y, MARGIN + sum(widths), y + heights[n]], fill=(241, 245, 249))
        x = MARGIN
        for c, lines in enumerate(row):
            d.rectangle([x, y, x + widths[c], y + heights[n]], outline=RULE, width=2)
            for k, line in enumerate(lines):
                d.text((x + pad, y + pad + k * line_h), line,
                       font=_font("bold" if n == 0 else "regular", size), fill=INK)
            x += widths[c]
        y += heights[n]
    img.save(path)


def _screens(slide: dict) -> list[tuple[str, list, float]]:
    """The screens one narration passage is shown on: (kind, content, share of its time)."""
    points, rows = slide["points"], slide.get("table") or []
    screens: list[tuple[str, list]] = []
    step = deck.POINTS_PER_SCREEN
    for i in range(0, len(points), step):
        screens.append(("points", points[i:i + step]))
    if rows and slide.get("picture") and not screens:
        screens.append(("points", []))
    if rows:
        body, per = rows[1:] or [], deck.ROWS_PER_SCREEN - 1
        for i in range(0, max(1, len(body)), per):
            screens.append(("table", [rows[0], *body[i:i + per]]))
    if not screens:
        screens.append(("points", []))
    weights = [max(8, len(" ".join(c if kind == "points" else " ".join(c) for c in content).split()))
               for kind, content in screens]
    return [(kind, content, w / sum(weights)) for (kind, content), w in zip(screens, weights)]


def _image_frame(path: Path, *, eyebrow: str, picture: Path, caption: str, footer: str) -> None:
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    _chrome(img, d, eyebrow=eyebrow, footer=footer)
    box_w, box_h = W - MARGIN * 2, H - 300
    with Image.open(picture) as src:
        art = src.convert("RGBA")
    art.thumbnail((box_w, box_h))
    top = 128 + (box_h - art.height) // 2
    img.paste(art, (MARGIN + (box_w - art.width) // 2, top), art)
    y = 128 + box_h + 18
    for line in _wrap(d, caption, _font("regular", 24), W - MARGIN * 2)[:2]:
        d.text((MARGIN, y), line, font=_font("regular", 24), fill=MUTED)
        y += 32
    img.save(path)


def _slide_points(text: str) -> tuple[str, list[str]]:
    lines = [ln.strip(" •-\t") for ln in text.split("\n") if ln.strip(" •-\t")]
    if not lines:
        return "", []
    return lines[0], [ln for ln in lines[1:] if len(ln) > 2][:8]


def _cues(paragraphs: list[str], clip_durations: list[float], offset: float) -> list[tuple[float, float, str]]:
    """Caption cues of at most ~14 words, timed to the narration."""
    cues: list[tuple[float, float, str]] = []

    def spread(text: str, start: float, length: float) -> None:
        words = text.split()
        chunks = [" ".join(words[i:i + 14]) for i in range(0, len(words), 14)] or [""]
        step = length / len(chunks)
        for i, chunk in enumerate(chunks):
            cues.append((start + i * step, start + (i + 1) * step, chunk))

    total = sum(clip_durations)
    if paragraphs and len(paragraphs) == len(clip_durations):
        t = offset
        for text, dur in zip(paragraphs, clip_durations):
            spread(text, t, dur)
            t += dur
    elif paragraphs and total:
        counts = [max(1, len(p.split())) for p in paragraphs]
        t = offset
        for text, n in zip(paragraphs, counts):
            length = total * n / sum(counts)
            spread(text, t, length)
            t += length
    return cues


def _ts(seconds: float, sep: str) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def _low_priority() -> dict:
    """Video assembly must never starve live course generation: OpenMAIC's narration
    (Kokoro) shares this CPU and gives up on a step after 30 s. Run FFmpeg at
    below-normal priority."""
    import os
    if os.name == "nt":
        return {"creationflags": 0x00004000}          # BELOW_NORMAL_PRIORITY_CLASS
    return {"preexec_fn": lambda: os.nice(10)}


FFMPEG_THREADS = ["-threads", "2"]   # leave cores free for narration and the API


def _run(cmd: list[str], what: str) -> None:
    cmd = [cmd[0], *FFMPEG_THREADS, *cmd[1:]] if cmd and cmd[0] == FFMPEG else cmd
    try:
        subprocess.run(cmd, capture_output=True, check=True, timeout=900, **_low_priority())
    except subprocess.CalledProcessError as exc:
        tail = (exc.stderr or b"").decode("utf-8", "replace")[-600:]
        raise AssemblyError(f"FFmpeg failed while {what}: {tail}") from exc
    except subprocess.TimeoutExpired as exc:
        raise AssemblyError(f"FFmpeg timed out while {what}.") from exc


def assemble_lesson(db: Session, lesson: Lesson, course: Course, *, position: str = "") -> Assembled:
    if not FFMPEG:
        raise AssemblyError("FFmpeg is not installed on the server.")
    blocks = list(db.scalars(select(ContentBlock).where(ContentBlock.lesson_id == lesson.id)
                             .order_by(ContentBlock.position)))
    built_from = signature(lesson, blocks)      # what this video is made from
    storage = get_storage()
    work = Path(tempfile.mkdtemp(prefix="minet-video-"))
    try:
        slides = [strip_to_text((b.data or {}).get("html") or (b.data or {}).get("text") or "")
                  for b in blocks if b.block_type in ("rich_text", "slide")]
        slides = [s for s in slides if s.strip()] or [f"{lesson.title}\n{lesson.description or ''}"]
        paragraphs = paragraphs_of(script_block(blocks))

        clips: list[Path] = []
        for b in blocks:
            if b.block_type != "audio":
                continue
            asset = db.get(MediaAsset, (b.data or {}).get("asset_id") or -1)
            if asset and storage.exists(asset.storage_key):
                clips.append(storage.path(asset.storage_key))
        durations: list[float] = []
        for clip in clips:
            try:
                durations.append(probe(clip).duration)
            except MediaInvalid:
                durations.append(0.0)
        clips = [c for c, d in zip(clips, durations) if d > 0]
        durations = [d for d in durations if d > 0]
        narrated = bool(clips)

        pictures: list[tuple[Path, str]] = []
        for b in blocks:
            if b.block_type in ("image", "diagram"):
                asset = db.get(MediaAsset, (b.data or {}).get("asset_id") or -1)
                if asset and asset.mime_type in ("image/png", "image/jpeg", "image/webp") \
                        and storage.exists(asset.storage_key):
                    pictures.append((storage.path(asset.storage_key),
                                     str((b.data or {}).get("caption") or "")))
        pictures = pictures[:4]

        # With a narration script: one slide per passage, each on screen while its own audio
        # clip plays. Without one: the lesson's text and pictures.
        script_slides = deck.current(blocks, lesson.title) if paragraphs else []
        art: dict[int, Path] = {}
        for b in deck.picture_blocks(blocks):
            asset = db.get(MediaAsset, int(b.data["asset_id"]))
            if asset and asset.mime_type in ("image/png", "image/jpeg", "image/webp") \
                    and storage.exists(asset.storage_key):
                art[int(asset.id)] = storage.path(asset.storage_key)
        if script_slides:
            shown = [("deck", i) for i in range(len(script_slides))]
            weights = [max(1, len(p.split())) for p in paragraphs]
        else:
            # Pictures get as long as an average slide and follow the first slide.
            weights = [max(1, len(s.split())) for s in slides]
            average = max(1, round(sum(weights) / len(weights)))
            shown = [("slide", i) for i in range(len(slides))]
            shown[1:1] = [("picture", i) for i in range(len(pictures))]
            weights = [weights[i] if kind == "slide" else average for kind, i in shown]
        if narrated and script_slides and len(durations) == len(shown):
            slide_secs = list(durations)                       # exact: one clip per slide
        elif narrated:
            spoken = sum(durations)
            slide_secs = [spoken * w / sum(weights) for w in weights]
        else:
            slide_secs = [min(30.0, max(6.0, w / 2.5)) for w in weights]
            if not script_slides:
                paragraphs = [slides[i] if kind == "slide" else pictures[i][1] or lesson.title
                              for kind, i in shown]
            durations = slide_secs
        total = INTRO_S + sum(slide_secs) + OUTRO_S

        footer = f"{course.title}  •  Minet Innovation Hub"
        _cover(work / "f0.png", course=course.title[:60], title=lesson.title,
               position=position, footer="Minet Kenya Innovation Hub")
        frames = [("f0.png", INTRO_S)]
        key_points: list[str] = []
        chapters = [{"title": "Intro", "start": 0.0}]
        clock = INTRO_S
        for i, ((kind, index), secs) in enumerate(zip(shown, slide_secs), start=1):
            start_at = clock
            clock += secs
            if kind == "deck":
                # One passage, one or more screens, sharing the time of its audio clip.
                slide = script_slides[index]
                heading = slide["heading"] or lesson.title
                picture = art.get(int(slide.get("picture") or 0))
                screens = _screens(slide)
                for n, (what, content, share) in enumerate(screens):
                    name = f"f{i}-{n}.png"
                    shown_title = heading if n == 0 else f"{heading} (continued)"
                    counter = f"{i} / {len(shown)}"
                    if what == "table":
                        _table_frame(work / name, eyebrow=lesson.title[:70], title=shown_title,
                                     rows=content, footer=footer, counter=counter)
                    else:
                        _frame(work / name, eyebrow=lesson.title[:70], title=shown_title,
                               body=content, footer=footer, counter=counter,
                               picture=picture if n == 0 else None)
                    frames.append((name, secs * share))
                if heading not in key_points:
                    key_points.append(heading)
                chapters.append({"title": heading[:80], "start": round(start_at, 2)})
                continue
            elif kind == "picture":
                heading = "Illustration"
                picture, caption = pictures[index]
                _image_frame(work / f"f{i}.png", eyebrow=lesson.title[:70], picture=picture,
                             caption=caption, footer=footer)
            else:
                heading, points = _slide_points(slides[index])
                key_points += points[:2]
                _frame(work / f"f{i}.png", eyebrow=lesson.title[:70],
                       title=heading or lesson.title, body=points, footer=footer)
            chapters.append({"title": (heading or lesson.title)[:80], "start": round(start_at, 2)})
            frames.append((f"f{i}.png", secs))
        covers: list[int] = []
        if script_slides:
            on_slides = {int(s["picture"]) for s in script_slides if s.get("picture")}
            for b in blocks:
                data = b.data or {}
                if b.block_type in ("rich_text", "slide") and "<a " not in str(data.get("html") or ""):
                    covers.append(b.id)                  # a link cannot be clicked in a video
                elif b.block_type in ("image", "diagram") and int(data.get("asset_id") or 0) in on_slides \
                        and int(data.get("asset_id") or 0) in art:
                    covers.append(b.id)
                elif b.block_type == "unsupported":      # leftover screen text of a widget
                    covers.append(b.id)
        if script_slides and len(key_points) > 6:        # spread across the whole lesson
            key_points = [key_points[round(n * (len(key_points) - 1) / 5)] for n in range(6)]
        _frame(work / "end.png", eyebrow="In summary", title=lesson.title,
               body=key_points[:6] or ["Well done. Continue to the next lesson."], footer=footer)
        frames.append(("end.png", OUTRO_S))
        chapters.append({"title": "Summary", "start": round(total - OUTRO_S, 2)})
        listing = "".join(f"file '{name}'\nduration {secs:.3f}\n" for name, secs in frames)
        (work / "frames.txt").write_text(listing + f"file '{frames[-1][0]}'\n", encoding="utf-8")

        cues = _cues(paragraphs, durations, INTRO_S)
        srt = "".join(f"{i}\n{_ts(a, ',')} --> {_ts(b, ',')}\n{t}\n\n" for i, (a, b, t) in enumerate(cues, 1))
        (work / "captions.srt").write_text(srt, encoding="utf-8")
        vtt = "WEBVTT\n\n" + "".join(f"{_ts(a, '.')} --> {_ts(b, '.')}\n{t}\n\n" for a, b, t in cues)

        if narrated:
            inputs, labels = [], []
            for i, clip in enumerate(clips):
                inputs += ["-i", str(clip)]
                labels.append(f"[{i}:a]aresample=24000,aformat=channel_layouts=mono[a{i}]")
            concat = "".join(f"[a{i}]" for i in range(len(clips)))
            graph = ";".join(labels) + f";{concat}concat=n={len(clips)}:v=0:a=1," \
                    f"adelay={int(INTRO_S * 1000)}:all=1,apad=whole_dur={total:.3f}[out]"
            _run([FFMPEG, "-y", *inputs, "-filter_complex", graph, "-map", "[out]",
                  "-ar", "24000", "-ac", "1", str(work / "audio.wav")], "joining the narration")
            audio = ["-i", str(work / "audio.wav")]
        else:
            audio = ["-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=r=24000:cl=mono"]

        out = work / "lesson.mp4"
        _run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(work / "frames.txt"), *audio,
              "-i", str(work / "captions.srt"),
              "-map", "0:v", "-map", "1:a", "-map", "2:s",
              "-vf", "fps=25,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
              "-tune", "stillimage", "-crf", "28", "-c:a", "aac", "-b:a", "96k",
              "-c:s", "mov_text", "-metadata:s:s:0", "language=eng",
              "-t", f"{total:.3f}", "-movflags", "+faststart", str(out)], "encoding the video")
        return Assembled(mp4_path=out, vtt=vtt, duration=total, narrated=narrated, workdir=work,
                         chapters=chapters, built_from=built_from,
                         covers=covers)
    except Exception:
        shutil.rmtree(work, ignore_errors=True)
        raise

