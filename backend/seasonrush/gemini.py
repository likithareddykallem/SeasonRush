"""Free AI provider: Google Gemini (free tier), for accounts where Bedrock and Transcribe are blocked.

`GeminiClient` answers the same `messages.create(...)` call the rest of the code makes to Claude, so
extraction and messages don't care which provider is behind it. `transcribe_bytes` does voice notes.

Free-tier limits are per model, so a busy or used-up model falls through to the next one.
On the free tier Google may use what we send to improve its products: demo data only.
"""

import base64
import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from seasonrush import config
from seasonrush.transcribe import TranscribeError, media_format

log = logging.getLogger(__name__)
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
THINKING = {"low": "MINIMAL", "medium": "MEDIUM", "high": "HIGH"}
MAX_INLINE_BYTES = 14_000_000  # the request limit is 20 MB, and base64 adds a third
MIME = {
    "ogg": "audio/ogg",
    "mp3": "audio/mp3",
    "mp4": "audio/m4a",
    "m4a": "audio/m4a",
    "wav": "audio/wav",
    "flac": "audio/flac",
    "webm": "audio/webm",
}
Post = Callable[[str, bytes, dict[str, str], float], tuple[int, bytes]]


class GeminiError(RuntimeError):
    pass


class RateLimitError(GeminiError):
    """Every model is busy or out of free requests. Step Functions retries on this name."""


def _post(url: str, body: bytes, headers: dict[str, str], timeout: float) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def _reason(code: int, raw: bytes) -> str:
    try:
        message = json.loads(raw)["error"]["message"]
    except (ValueError, KeyError, TypeError):
        message = raw.decode(errors="replace")[:200]
    key_problem = code in (401, 403) or "API key" in message
    return f"HTTP {code}: {message}" + (" (check GEMINI_API_KEY)" if key_problem else "")


def generate(
    parts: list[dict],
    *,
    api_key: str,
    models: list[str],
    system: str | None = None,
    schema: dict | None = None,
    effort: str = "low",
    max_tokens: int = 8000,
    timeout: float = 40,
    rounds: int = 2,
    post: Post = _post,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[str, str]:
    """One answer: (text, stop_reason), with stop_reason end_turn | max_tokens | refusal."""
    generation: dict = {
        "maxOutputTokens": max_tokens,
        "thinkingConfig": {"thinkingLevel": THINKING.get(effort, "MEDIUM")},
    }
    if schema:
        generation |= {"responseMimeType": "application/json", "responseJsonSchema": schema}
    request: dict = {"contents": [{"role": "user", "parts": parts}], "generationConfig": generation}
    if system:
        request["systemInstruction"] = {"parts": [{"text": system}]}
    body = json.dumps(request, ensure_ascii=False).encode()
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}

    problem = ""
    for attempt in range(rounds):
        if attempt:
            sleep(3 * attempt)
        for model in models:
            try:
                code, raw = post(URL.format(model=model), body, headers, timeout)
            except OSError as e:  # timeouts and network errors
                problem = f"{model}: {e or type(e).__name__}"
                log.warning("gemini: %s", problem)
                continue
            if code == 200:
                return _answer(json.loads(raw))
            problem = f"{model}: {_reason(code, raw)}"
            if code not in (404, 429) and code < 500:
                raise GeminiError(problem)  # a bad key or request fails the same way on every model
            log.warning("gemini: %s", problem)
    raise RateLimitError(f"no Gemini model could answer; last problem: {problem}")


def _answer(r: dict) -> tuple[str, str]:
    if not r.get("candidates"):
        return "", "refusal"  # the prompt was blocked
    c = r["candidates"][0]
    text = "".join(p.get("text", "") for p in c.get("content", {}).get("parts", []) if not p.get("thought"))
    finish = c.get("finishReason", "STOP")
    return text, {"STOP": "end_turn", "MAX_TOKENS": "max_tokens"}.get(finish, "refusal")


# ------------------------------------------------------------------------------- same call as Claude
@dataclass
class Block:
    text: str
    type: str = "text"


@dataclass
class Response:
    content: list[Block]
    stop_reason: str


def _parts(content: str | list[dict]) -> list[dict]:
    if isinstance(content, str):
        return [{"text": content}]
    out = []
    for b in content:
        if b["type"] == "image":
            out.append({"inlineData": {"mimeType": b["source"]["media_type"], "data": b["source"]["data"]}})
        else:
            out.append({"text": b["text"]})
    return out


class GeminiClient:
    def __init__(self, api_key: str, timeout: float = 40, rounds: int = 2, post: Post = _post):
        self._key, self._timeout, self._rounds, self._post = api_key, timeout, rounds, post
        self.messages = self

    def with_options(self, *, timeout: float, max_retries: int = 1) -> "GeminiClient":
        return GeminiClient(self._key, timeout, max(1, max_retries), self._post)

    def create(
        self,
        *,
        model: str,
        messages: list[dict],
        max_tokens: int,
        system: str | None = None,
        output_config: dict | None = None,
    ) -> Response:
        options = output_config or {}
        text, stop = generate(
            _parts(messages[0]["content"]),
            api_key=self._key,
            models=list(dict.fromkeys([model, *config.GEMINI_MODELS])),
            system=system,
            schema=options.get("format", {}).get("schema"),
            effort=options.get("effort", "medium"),
            max_tokens=max_tokens,
            timeout=self._timeout,
            rounds=self._rounds,
            post=self._post,
        )
        return Response([Block(text)] if text else [], stop)


# ------------------------------------------------------------------------------- voice notes
TRANSCRIBE_PROMPT = """Write down exactly what is said in this voice note to an Indian tailor shop.
The speaker uses Telugu, Hindi or English, often mixed. First decide `language`, the main language.
Then write the whole transcript in that one language's script: only Telugu letters for Telugu, only
Devanagari for Hindi, only Latin for English. Borrowed English words (blouse, advance, GPay) go in the same
script. Never put Devanagari letters in a Telugu transcript. Write numbers as digits 0-9. Do not translate, summarise, correct or add anything. Keep names as spoken. If there is no clear speech, return an empty transcript."""
LANGUAGE_CODES = {"te": "te-IN", "hi": "hi-IN", "en": "en-IN", "other": None}
TRANSCRIPT_SCHEMA = {
    "type": "object",
    "properties": {
        "language": {"type": "string", "enum": list(LANGUAGE_CODES)},
        "transcript": {"type": "string"},
    },
    "required": ["language", "transcript"],
    "additionalProperties": False,
}


def transcribe_bytes(
    audio: bytes,
    filename: str,
    *,
    api_key: str,
    post: Post = _post,
    sleep: Callable[[float], None] = time.sleep,
) -> dict:
    """Audio bytes -> {"text", "language", "language_score", "job"}, like transcribe.transcribe()."""
    mime = MIME.get(media_format(filename))
    if not mime:
        raise TranscribeError(f"{Path(filename).suffix} voice notes are not supported, send ogg, m4a or mp3")
    if len(audio) > MAX_INLINE_BYTES:
        raise TranscribeError("the voice note is too long: send a shorter one")
    try:
        text, stop = generate(
            [
                {"inlineData": {"mimeType": mime, "data": base64.b64encode(audio).decode()}},
                {"text": TRANSCRIBE_PROMPT},
            ],
            api_key=api_key,
            models=config.GEMINI_MODELS,
            schema=TRANSCRIPT_SCHEMA,
            post=post,
            sleep=sleep,
        )
    except GeminiError as e:
        raise TranscribeError(f"speech-to-text failed, {e}") from e
    if stop != "end_turn":
        raise TranscribeError(f"speech-to-text gave no answer ({stop})")
    try:
        r = json.loads(text)
        heard, language = r["transcript"].strip(), r["language"]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise TranscribeError("speech-to-text returned an unreadable answer") from e
    if not heard:
        raise TranscribeError("no speech was heard in the voice note")
    return {"text": heard, "language": LANGUAGE_CODES.get(language), "language_score": None, "job": None}
