import io
import json

import pytest
from seasonrush.transcribe import TranscribeError, media_format, transcribe, upload_key


class FakeTranscribe:
    def __init__(self, statuses):
        self.statuses = list(statuses)
        self.started = None

    def start_transcription_job(self, **kw):
        self.started = kw

    def get_transcription_job(self, TranscriptionJobName):
        status = self.statuses.pop(0)
        return {
            "TranscriptionJob": {
                "TranscriptionJobStatus": status,
                "LanguageCode": "te-IN",
                "IdentifiedLanguageScore": 0.93,
                "FailureReason": "bad audio",
            }
        }


class FakeS3:
    def get_object(self, Bucket, Key):
        body = {"results": {"transcripts": [{"transcript": "డిజైనర్ బ్లౌజ్ 22 కి కావాలి"}]}}
        return {"Body": io.BytesIO(json.dumps(body).encode())}


def test_opus_voice_notes_become_ogg():
    assert upload_key("PTT-20261217-WA0003.opus").endswith(".ogg")
    assert media_format("inbox/x.ogg") == "ogg" and media_format("a.m4a") == "m4a"
    with pytest.raises(TranscribeError):
        media_format("a.docx")


def test_transcribe_identifies_language_and_reads_output():
    t = FakeTranscribe(["IN_PROGRESS", "COMPLETED"])
    out = transcribe("b", "inbox/x.ogg", transcribe_client=t, s3_client=FakeS3(), sleep=lambda s: None)
    assert out["text"].startswith("డిజైనర్") and out["language"] == "te-IN"
    assert t.started["IdentifyLanguage"] is True and "te-IN" in t.started["LanguageOptions"]
    assert t.started["OutputBucketName"] == "b"


def test_transcribe_failure_and_timeout():
    with pytest.raises(TranscribeError, match="bad audio"):
        transcribe(
            "b",
            "x.ogg",
            transcribe_client=FakeTranscribe(["FAILED"]),
            s3_client=FakeS3(),
            sleep=lambda s: None,
        )
    with pytest.raises(TranscribeError, match="longer"):
        transcribe(
            "b",
            "x.ogg",
            transcribe_client=FakeTranscribe(["IN_PROGRESS"] * 5),
            s3_client=FakeS3(),
            timeout_s=4,
            poll_s=2,
            sleep=lambda s: None,
        )
