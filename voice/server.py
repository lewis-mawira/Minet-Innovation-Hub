"""Local Kokoro text-to-speech server with the OpenAI/Lemonade `/v1/audio/speech` shape.

Private: bind to 127.0.0.1 only. OpenMAIC's `lemonade-tts` preset calls it during course
generation; learners never touch it.

    .venv\\Scripts\\python -m uvicorn server:app --host 127.0.0.1 --port 8880
"""
import io
import shutil
import subprocess
import time
from pathlib import Path

import soundfile as sf
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from kokoro_onnx import Kokoro
from pydantic import BaseModel, Field

HERE = Path(__file__).parent
kokoro = Kokoro(str(HERE / "kokoro-v1.0.onnx"), str(HERE / "voices-v1.0.bin"))
VOICES = set(kokoro.get_voices())
FFMPEG = shutil.which("ffmpeg")
app = FastAPI(title="Kokoro TTS (local)")


class SpeechIn(BaseModel):
    model: str = "kokoro-v1"
    input: str = Field(min_length=1, max_length=20000)
    voice: str = "af_heart"
    speed: float = Field(1.0, ge=0.5, le=2.0)
    response_format: str = "wav"


@app.get("/v1/models")
def models():
    return {"object": "list", "data": [{"id": "kokoro-v1", "object": "model"}]}


@app.get("/health")
def health():
    return {"status": "ok", "voices": len(VOICES)}


@app.post("/v1/audio/speech")
def speech(body: SpeechIn):
    voice = body.voice if body.voice in VOICES else "af_heart"
    lang = "en-gb" if voice.startswith(("bf_", "bm_")) else "en-us"
    started = time.perf_counter()
    samples, rate = kokoro.create(body.input, voice=voice, speed=body.speed, lang=lang)
    wav = io.BytesIO()
    sf.write(wav, samples, rate, format="WAV")
    audio, mime = wav.getvalue(), "audio/wav"
    fmt = body.response_format.lower()
    if fmt == "mp3":
        if not FFMPEG:
            raise HTTPException(400, "mp3 needs ffmpeg on PATH; request wav instead.")
        audio = subprocess.run([FFMPEG, "-loglevel", "error", "-i", "pipe:0", "-f", "mp3",
                                "-b:a", "96k", "pipe:1"], input=audio, capture_output=True,
                               check=True).stdout
        mime = "audio/mpeg"
    elif fmt not in ("wav", "pcm"):
        raise HTTPException(400, f"Unsupported response_format: {fmt}")
    seconds = len(samples) / rate
    took = time.perf_counter() - started
    print(f"tts {len(body.input)} chars -> {seconds:.1f}s audio in {took:.1f}s ({voice})", flush=True)
    return Response(audio, media_type=mime)
