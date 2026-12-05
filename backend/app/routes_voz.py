import os
import threading
import time
from collections import defaultdict, deque

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .db import get_db
from .models import AuditEvent, User
from .security import get_current_user

router = APIRouter()

ELEVENLABS_API_URL = "https://api.elevenlabs.io/v1"
DEFAULT_VOICE_ID = "JBFqnCBsd6RMkjVDRZzb"
DEFAULT_TTS_MODEL = "eleven_flash_v2_5"
DEFAULT_STT_MODEL = "scribe_v1"
MAX_TEXT_CHARS = 2500
MAX_AUDIO_BYTES = 10 * 1024 * 1024
RATE_LIMIT = 30
RATE_WINDOW_SECONDS = 5 * 60
ALLOWED_AUDIO_TYPES = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "mp4",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
}

_request_times = defaultdict(deque)
_request_times_lock = threading.Lock()


class TTSRequest(BaseModel):
    texto: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)


def _key_or_503():
    key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    if not key:
        raise HTTPException(status_code=503, detail="Voz ElevenLabs indisponível")
    return key


def _limit_request(user_id: int, action: str):
    now = time.monotonic()
    with _request_times_lock:
        requests = _request_times[(user_id, action)]
        while requests and now - requests[0] >= RATE_WINDOW_SECONDS:
            requests.popleft()
        if len(requests) >= RATE_LIMIT:
            raise HTTPException(status_code=429, detail="Limite de solicitações de voz excedido.")
        requests.append(now)


def _record_request(db: Session, user: User, action: str, data: dict):
    db.add(AuditEvent(
        entity="voz",
        entity_id=user.id,
        action=action,
        actor_id=user.id,
        data_json=data,
    ))
    db.commit()


def _voice_id():
    return os.getenv("ELEVENLABS_VOICE_ID", DEFAULT_VOICE_ID).strip() or DEFAULT_VOICE_ID


def _upstream_error():
    return HTTPException(status_code=503, detail="Voz ElevenLabs indisponível")


@router.get("/api/voz/status")
def voz_status(user: User = Depends(get_current_user)):
    return {
        "elevenlabs": bool(os.getenv("ELEVENLABS_API_KEY", "").strip()),
        "voz": _voice_id(),
    }


@router.post("/api/voz/tts")
def voz_tts(
    payload: TTSRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _limit_request(user.id, "tts")
    _record_request(db, user, "voz_tts", {"caracteres": len(payload.texto)})
    key = _key_or_503()
    model_id = os.getenv("ELEVENLABS_TTS_MODEL", DEFAULT_TTS_MODEL).strip() or DEFAULT_TTS_MODEL
    client = httpx.Client(timeout=30.0)
    try:
        request = client.build_request(
            "POST",
            f"{ELEVENLABS_API_URL}/text-to-speech/{_voice_id()}",
            params={"output_format": "mp3_44100_128"},
            headers={"xi-api-key": key, "Accept": "audio/mpeg"},
            json={"text": payload.texto, "model_id": model_id},
        )
        upstream = client.send(request, stream=True)
    except httpx.HTTPError:
        client.close()
        raise _upstream_error()

    if not upstream.is_success:
        upstream.close()
        client.close()
        raise _upstream_error()

    def stream_audio():
        try:
            yield from upstream.iter_bytes()
        except httpx.HTTPError:
            return
        finally:
            upstream.close()
            client.close()

    return StreamingResponse(stream_audio(), media_type="audio/mpeg")


@router.post("/api/voz/stt")
def voz_stt(
    audio: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    media_type = (audio.content_type or "").split(";", 1)[0].strip().lower()
    extension = ALLOWED_AUDIO_TYPES.get(media_type)
    if extension is None:
        raise HTTPException(status_code=415, detail="Formato de áudio não permitido.")

    audio_bytes = audio.file.read(MAX_AUDIO_BYTES + 1)
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Áudio excede o limite de 10 MB.")

    _limit_request(user.id, "stt")
    _record_request(db, user, "voz_stt", {"bytes": len(audio_bytes)})
    key = _key_or_503()
    model_id = os.getenv("ELEVENLABS_STT_MODEL", DEFAULT_STT_MODEL).strip() or DEFAULT_STT_MODEL
    try:
        with httpx.Client(timeout=30.0) as client:
            upstream = client.post(
                f"{ELEVENLABS_API_URL}/speech-to-text",
                headers={"xi-api-key": key},
                data={"model_id": model_id, "language_code": "pt"},
                files={"file": (f"audio.{extension}", audio_bytes, media_type)},
            )
    except httpx.HTTPError:
        raise _upstream_error()

    if not upstream.is_success:
        raise _upstream_error()
    try:
        transcript = upstream.json().get("text")
    except (ValueError, AttributeError):
        raise _upstream_error()
    if not isinstance(transcript, str):
        raise _upstream_error()
    return {"texto": transcript}
