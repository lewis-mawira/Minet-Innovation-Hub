"""ffprobe-based inspection and validation of media files."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

FFMPEG = os.getenv("FFMPEG_PATH") or shutil.which("ffmpeg")
FFPROBE = os.getenv("FFPROBE_PATH") or shutil.which("ffprobe")


def available() -> bool:
    return bool(FFMPEG and FFPROBE)


class MediaInvalid(ValueError):
    pass


@dataclass
class Probe:
    duration: float
    width: int | None
    height: int | None
    video_codec: str | None
    audio_codec: str | None
    format_name: str


def probe(path: str | Path) -> Probe:
    if not FFPROBE:
        raise MediaInvalid("ffprobe is not installed on the server.")
    try:
        out = subprocess.run(
            [FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
             str(path)], capture_output=True, check=True, timeout=60).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise MediaInvalid("The file is not a readable audio or video file.") from exc
    data = json.loads(out or b"{}")
    streams = data.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    return Probe(duration=float((data.get("format") or {}).get("duration") or 0),
                 width=video and video.get("width"), height=video and video.get("height"),
                 video_codec=video and video.get("codec_name"),
                 audio_codec=audio and audio.get("codec_name"),
                 format_name=(data.get("format") or {}).get("format_name", ""))


PLAYABLE_VIDEO = {"h264", "vp8", "vp9", "av1"}


def validate_video(path: str | Path, *, max_seconds: int = 1800) -> Probe:
    """A video browsers can play, of sane size and length."""
    info = probe(path)
    if not info.video_codec:
        raise MediaInvalid("The file has no video stream.")
    if info.video_codec not in PLAYABLE_VIDEO:
        raise MediaInvalid(f"Video codec '{info.video_codec}' does not play in browsers; "
                           "upload an MP4 (H.264) or WebM file.")
    if not info.duration or info.duration < 0.5:
        raise MediaInvalid("The video is empty.")
    if info.duration > max_seconds:
        raise MediaInvalid(f"The video is longer than {max_seconds // 60} minutes.")
    if info.width and info.height and (info.width > 3840 or info.height > 2160):
        raise MediaInvalid("The video is larger than 4K.")
    return info
