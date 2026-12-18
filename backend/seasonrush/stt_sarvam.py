"""Plan B speech-to-text: Sarvam AI (Indian languages), for accounts where Amazon Transcribe is blocked.

Same result shape as transcribe.transcribe(). One synchronous request; Sarvam detects the language and
takes WhatsApp's Ogg/Opus files as they are. Meant for voice notes up to about 30 seconds.
"""

import json
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from pathlib import Path

from seasonrush import config
from seasonrush.transcribe import TranscribeError, media_format

URL = "https://api.sarvam.ai/speech-to-text"
MIME = {
    "ogg": "audio/ogg",
    "mp3": "audio/mpeg",
    "mp4": "audio/mp4",
    "m4a": "audio/mp4",
    "wav": "audio/wav",
    "flac": "audio/flac",
    "amr": "audio/amr",
    "webm": "audio/webm",
}


def _multipart(fields: dict[str, str], filename: str, mime: str, audio: bytes) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    out = b""
    for name, value in fields.items():
        out += f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
    out += (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {mime}\r\n\r\n"
    ).encode()
    out += audio + f"\r\n--{boundary}--\r\n".encode()
    return out, f"multipart/form-data; boundary={boundary}"


def _post(body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
    req = urllib.request.Request(URL, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def _reason(code: int, raw: bytes) -> str:
    try:
        message = json.loads(raw)["error"]["message"]
    except (ValueError, KeyError, TypeError):
        message = raw.decode(errors="replace")[:200]
    hint = {
        400: " (voice notes over 30 seconds are not supported: send a shorter one)",
        402: " (no Sarvam credits left)",
        403: " (check SARVAM_API_KEY)",
    }.get(code, "")
    return f"speech-to-text failed, HTTP {code}: {message}{hint}"


def transcribe_bytes(
    audio: bytes,
    filename: str,
    *,
    api_key: str,
    post: Callable[[bytes, dict[str, str]], tuple[int, bytes]] = _post,
    sleep: Callable[[float], None] = time.sleep,
) -> dict:
    """Audio bytes -> {"text", "language", "language_score", "job"}."""
    fmt = media_format(filename)
    body, ctype = _multipart(
        {"model": config.SARVAM_MODEL, "mode": "transcribe", "language_code": "unknown"},
        f"note{Path(filename).suffix.lower()}",
        MIME[fmt],
        audio,
    )
    headers = {"api-subscription-key": api_key, "Content-Type": ctype}
    for attempt in range(3):
        code, raw = post(body, headers)
        if code not in (429, 500, 503) or attempt == 2:
            break
        sleep(2**attempt)
    if code != 200:
        raise TranscribeError(_reason(code, raw))
    r = json.loads(raw)
    text = (r.get("transcript") or "").strip()
    if not text:
        raise TranscribeError("no speech was heard in the voice note")
    return {
        "text": text,
        "language": r.get("language_code"),
        "language_score": r.get("language_probability"),
        "job": r.get("request_id"),
    }
