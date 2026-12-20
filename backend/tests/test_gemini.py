"""Free provider: Gemini for orders, messages and voice notes."""

import copy
import json

import pytest
from seasonrush import config, gemini
from seasonrush.extract import extract_order
from seasonrush.gemini import GeminiClient, GeminiError, RateLimitError, transcribe_bytes
from seasonrush.seed import DEMO_TODAY, demo_shop
from seasonrush.transcribe import TranscribeError

from tests.fakes import SNEHA


def answer(text, finish="STOP"):
    parts = [{"text": "hmm", "thought": True}, {"text": text}]
    body = {"candidates": [{"content": {"parts": parts}, "finishReason": finish}]}
    return 200, json.dumps(body).encode()


def error(code, message="no"):
    return code, json.dumps({"error": {"message": message}}).encode()


class Post:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, url, body, headers, timeout):
        self.calls.append((url, json.loads(body), headers, timeout))
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a


def test_extracts_an_order_with_the_same_checks():
    post = Post(answer(json.dumps(copy.deepcopy(SNEHA))))
    d = extract_order(
        GeminiClient("k", post=post),
        shop=demo_shop(),
        today=DEMO_TODAY,
        text="hello",
        images=[(b"img", "image/jpeg")],
        model="gemini-3.6-flash",
    )
    assert d["items"] and d["checks"]  # "hello" grounds nothing, so everything is flagged
    url, body, headers, _ = post.calls[0]
    assert "gemini-3.6-flash:generateContent" in url and headers["x-goog-api-key"] == "k"
    assert body["contents"][0]["parts"][0]["inlineData"]["mimeType"] == "image/jpeg"
    assert body["generationConfig"]["responseJsonSchema"]["type"] == "object"
    assert body["systemInstruction"]["parts"][0]["text"]


@pytest.mark.parametrize("first", [error(429), error(503), error(404), TimeoutError("slow")])
def test_falls_through_to_the_next_free_model(first):
    post = Post(first, answer("ok"))
    r = GeminiClient("k", post=post).create(
        model=config.GEMINI_MODELS[0], max_tokens=10, messages=[{"role": "user", "content": "hi"}]
    )
    assert r.content[0].text == "ok"
    assert config.GEMINI_MODELS[1] in post.calls[1][0]


def test_bad_key_stops_at_once_with_a_hint():
    post = Post(error(400, "API key not valid."))
    with pytest.raises(GeminiError, match="GEMINI_API_KEY"):
        gemini.generate([], api_key="k", models=["a", "b"], post=post)
    assert len(post.calls) == 1


def test_all_models_busy():
    post = Post(*[error(429)] * 4)
    with pytest.raises(RateLimitError):  # the name Step Functions retries on
        gemini.generate([], api_key="k", models=["a", "b"], post=post, sleep=lambda s: None)


def test_message_calls_stay_inside_the_api_time_limit():
    post = Post(error(503), error(503))
    c = GeminiClient("k", post=post).with_options(timeout=10, max_retries=1)
    with pytest.raises(RateLimitError):
        c.messages.create(model="gemini-3.6-flash", max_tokens=9, messages=[{"role": "user", "content": "x"}])
    assert sum(call[3] for call in post.calls) < 29


def test_blocked_prompt_is_a_refusal():
    post = Post((200, b'{"promptFeedback": {"blockReason": "SAFETY"}}'))
    assert gemini.generate([], api_key="k", models=["a"], post=post) == ("", "refusal")


def test_voice_note():
    post = Post(answer('{"transcript": " రెండు బ్లౌజులు ", "language": "te"}'))
    out = transcribe_bytes(b"OggS", "PTT-1.opus", api_key="k", post=post)
    assert out["text"] == "రెండు బ్లౌజులు" and out["language"] == "te-IN"
    assert post.calls[0][1]["contents"][0]["parts"][0]["inlineData"]["mimeType"] == "audio/ogg"


@pytest.mark.parametrize(
    ("reply", "why"),
    [
        (answer('{"transcript": "", "language": "other"}'), "no speech"),
        (answer("{}"), "unreadable"),
        (answer("", "SAFETY"), "no answer"),
        (error(403), "GEMINI_API_KEY"),
    ],
)
def test_voice_note_problems_are_explained(reply, why):
    with pytest.raises(TranscribeError, match=why):
        transcribe_bytes(b"x", "a.m4a", api_key="k", post=Post(reply))


def test_model_id_ignores_claude_names():
    assert config.model_id("anthropic.claude-opus-5-5", "gemini") == config.GEMINI_MODELS[0]
    assert config.model_id("gemini-3.5-flash-lite", "gemini") == "gemini-3.5-flash-lite"
