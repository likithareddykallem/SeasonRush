"""Plan B providers: Sarvam speech-to-text and Claude through Anthropic's own API."""

import json

import anthropic
import pytest
from seasonrush import config, extract, keys
from seasonrush.stt_sarvam import transcribe_bytes
from seasonrush.transcribe import TranscribeError


def reply(code=200, **body):
    return code, json.dumps(body).encode()


def test_voice_note_request_and_result():
    seen = {}

    def post(body, headers):
        seen.update(body=body, headers=headers)
        return reply(transcript=" రెండు బ్లౌజులు ", language_code="te-IN", language_probability=0.98)

    out = transcribe_bytes(b"OggS-audio", "PTT-1.opus", api_key="k", post=post)
    assert out["text"] == "రెండు బ్లౌజులు" and out["language"] == "te-IN"
    assert seen["headers"]["api-subscription-key"] == "k"
    assert b"OggS-audio" in seen["body"] and b"audio/ogg" in seen["body"]
    assert b'name="language_code"\r\n\r\nunknown' in seen["body"]


def test_busy_is_retried_then_works():
    answers = [reply(503), reply(429), reply(transcript="ok", language_code="en-IN")]
    out = transcribe_bytes(b"x", "a.m4a", api_key="k", post=lambda b, h: answers.pop(0), sleep=lambda s: None)
    assert out["text"] == "ok" and not answers


@pytest.mark.parametrize(("code", "hint"), [(400, "30 seconds"), (402, "credits"), (403, "SARVAM_API_KEY")])
def test_errors_tell_the_tailor_what_to_do(code, hint):
    with pytest.raises(TranscribeError, match=hint):
        transcribe_bytes(b"x", "a.ogg", api_key="k", post=lambda b, h: reply(code, error={"message": "no"}))


def test_silence_is_an_error_not_an_empty_order():
    with pytest.raises(TranscribeError, match="no speech"):
        transcribe_bytes(b"x", "a.ogg", api_key="k", post=lambda b, h: reply(transcript=""))


def test_client_follows_the_provider(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    keys.api_key.cache_clear()
    monkeypatch.setattr(config, "LLM_PROVIDER", "anthropic")
    assert type(extract.make_client()) is anthropic.Anthropic
    keys.api_key.cache_clear()


def test_model_ids_per_provider():
    assert config.model_id("anthropic.claude-opus-5-5", "anthropic") == "claude-opus-5-5"
    assert config.model_id("claude-opus-5-5", "bedrock") == "anthropic.claude-opus-5-5"
    assert config.model_id("anthropic.claude-opus-5-5", "bedrock") == "anthropic.claude-opus-5-5"


def test_missing_key_is_explained(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.setattr(config, "KEYS_PREFIX", "")
    keys.api_key.cache_clear()
    with pytest.raises(keys.MissingKey, match=".env"):
        keys.api_key("SARVAM_API_KEY")
