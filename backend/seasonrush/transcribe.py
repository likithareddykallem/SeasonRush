"""WhatsApp voice note -> text with Amazon Transcribe (batch), auto-identifying the language.

Telugu (te-IN) is supported by Transcribe in batch mode only, which suits voice notes.
WhatsApp voice notes are Ogg/Opus files (.opus); we upload them with a .ogg key and MediaFormat=ogg.
"""

import json
import time
import uuid
from pathlib import Path
from typing import Any

from seasonrush import config

MEDIA_FORMATS = {
    ".ogg": "ogg",
    ".opus": "ogg",
    ".oga": "ogg",
    ".mp3": "mp3",
    ".mp4": "mp4",
    ".m4a": "m4a",
    ".wav": "wav",
    ".flac": "flac",
    ".amr": "amr",
    ".webm": "webm",
}


class TranscribeError(RuntimeError):
    pass


def media_format(path_or_key: str) -> str:
    ext = Path(path_or_key).suffix.lower()
    if ext not in MEDIA_FORMATS:
        raise TranscribeError(f"unsupported audio type {ext!r}; supported: {', '.join(MEDIA_FORMATS)}")
    return MEDIA_FORMATS[ext]


def upload_key(filename: str) -> str:
    """S3 key for an uploaded voice note; .opus is stored as .ogg (same container)."""
    stem, ext = Path(filename).stem, Path(filename).suffix.lower()
    if ext == ".opus":
        ext = ".ogg"
    safe = "".join(c for c in stem if c.isalnum() or c in "-_")[:40] or "note"
    return f"inbox/{uuid.uuid4().hex[:8]}-{safe}{ext}"


def transcribe(
    bucket: str,
    key: str,
    *,
    transcribe_client: Any,
    s3_client: Any,
    languages: list[str] | None = None,
    timeout_s: float | None = None,
    poll_s: float = 2.0,
    sleep=time.sleep,
) -> dict:
    """Run a batch job and return {"text", "language", "language_score", "job"}."""
    languages = languages or config.TRANSCRIBE_LANGUAGES
    timeout_s = timeout_s or config.TRANSCRIBE_TIMEOUT_S
    job = f"sr-{uuid.uuid4().hex[:12]}"
    out_key = f"transcripts/{job}.json"
    params = {
        "TranscriptionJobName": job,
        "Media": {"MediaFileUri": f"s3://{bucket}/{key}"},
        "MediaFormat": media_format(key),
        "OutputBucketName": bucket,
        "OutputKey": out_key,
    }
    if len(languages) >= 2:
        params.update(IdentifyLanguage=True, LanguageOptions=languages)
    else:
        params["LanguageCode"] = languages[0]
    transcribe_client.start_transcription_job(**params)

    waited = 0.0
    while True:
        j = transcribe_client.get_transcription_job(TranscriptionJobName=job)["TranscriptionJob"]
        status = j["TranscriptionJobStatus"]
        if status == "COMPLETED":
            break
        if status == "FAILED":
            raise TranscribeError(j.get("FailureReason", "transcription failed"))
        if waited >= timeout_s:
            raise TranscribeError(f"transcription took longer than {timeout_s:.0f}s")
        sleep(poll_s)
        waited += poll_s

    body = json.loads(s3_client.get_object(Bucket=bucket, Key=out_key)["Body"].read())
    transcripts = body.get("results", {}).get("transcripts", [])
    text = " ".join(t.get("transcript", "") for t in transcripts).strip()
    return {
        "text": text,
        "language": j.get("LanguageCode"),
        "language_score": j.get("IdentifiedLanguageScore"),
        "job": job,
    }
