"""Speech-to-text outside AWS, for STT_PROVIDER=gemini or sarvam."""

from seasonrush import config, gemini, stt_sarvam
from seasonrush.keys import api_key


def transcribe_hosted(audio: bytes, filename: str) -> dict:
    if config.STT_PROVIDER == "gemini":
        return gemini.transcribe_bytes(audio, filename, api_key=api_key("GEMINI_API_KEY"))
    if config.STT_PROVIDER == "sarvam":
        return stt_sarvam.transcribe_bytes(audio, filename, api_key=api_key("SARVAM_API_KEY"))
    raise ValueError(f"unknown STT_PROVIDER: {config.STT_PROVIDER}")
