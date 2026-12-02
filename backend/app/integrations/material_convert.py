"""Turn Office documents into Markdown that OpenMAIC can read.

OpenMAIC extracts PDF, TXT and Markdown by itself; Word and PowerPoint need an extra
document-parsing provider. Rather than require one, Minet extracts the text locally and
sends Markdown. The original file stays in Minet's storage untouched.

    convert(filename, payload) -> (new_filename, markdown_bytes) or None if not convertible
"""
from __future__ import annotations

import io
from pathlib import PurePath

CONVERTIBLE = {".docx", ".pptx", ".csv"}


def _docx(payload: bytes) -> str:
    from docx import Document
    doc = Document(io.BytesIO(payload))
    lines: list[str] = []
    body = doc.element.body
    for child in body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            from docx.text.paragraph import Paragraph
            p = Paragraph(child, doc)
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name or "").lower() if p.style is not None else ""
            if style.startswith("heading"):
                level = "".join(ch for ch in style if ch.isdigit()) or "1"
                lines.append(f"{'#' * min(int(level) + 1, 6)} {text}")
            elif style.startswith("title"):
                lines.append(f"# {text}")
            elif "list" in style:
                lines.append(f"- {text}")
            else:
                lines.append(text)
        elif tag == "tbl":
            from docx.table import Table
            rows = [[c.text.strip().replace("\n", " ") for c in r.cells] for r in Table(child, doc).rows]
            if rows:
                lines.append("| " + " | ".join(rows[0]) + " |")
                lines.append("|" + " --- |" * len(rows[0]))
                lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def _pptx(payload: bytes) -> str:
    from pptx import Presentation
    deck = Presentation(io.BytesIO(payload))
    out: list[str] = []
    for number, slide in enumerate(deck.slides, start=1):
        title = slide.shapes.title.text.strip() if slide.shapes.title is not None and \
            slide.shapes.title.has_text_frame else ""
        out.append(f"## Slide {number}{': ' + title if title else ''}")
        for shape in slide.shapes:
            if shape is slide.shapes.title:
                continue
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    text = "".join(run.text for run in para.runs).strip()
                    if text:
                        out.append(f"{'  ' * para.level}- {text}")
            if getattr(shape, "has_table", False) and shape.has_table:
                rows = [[c.text.strip().replace("\n", " ") for c in r.cells] for r in shape.table.rows]
                if rows:
                    out.append("| " + " | ".join(rows[0]) + " |")
                    out.append("|" + " --- |" * len(rows[0]))
                    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                out.append(f"\nSpeaker notes: {notes}")
        out.append("")
    return "\n".join(out).strip() + "\n"


def convert(filename: str, payload: bytes) -> tuple[str, bytes] | None:
    suffix = PurePath(filename).suffix.lower()
    if suffix not in CONVERTIBLE:
        return None
    if suffix == ".csv":   # already text: send it as plain text
        return f"{PurePath(filename).stem}.txt", payload
    text = _docx(payload) if suffix == ".docx" else _pptx(payload)
    stem = PurePath(filename).stem
    header = f"# {stem}\n\n_Converted from {filename} by Minet for AI course generation._\n\n"
    return f"{stem}.md", (header + text).encode("utf-8")
