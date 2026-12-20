"""Check the configured AI and speech-to-text providers with real calls (free on Gemini's free tier).

python scripts/smoke_ai.py                       # a Telugu text + a Hindi voice note made with Polly
python scripts/smoke_ai.py --voice note.opus     # your own voice note (Telugu, Hindi or English)
"""

import argparse
import time
from pathlib import Path

import _bootstrap  # noqa: F401
from aws_helpers import transcribe_file
from seasonrush import config
from seasonrush.extract import extract_order, make_client
from seasonrush.seed import DEMO_TODAY, demo_shop

ROOT = Path(__file__).resolve().parents[1]
HINDI = "नमस्ते भैया, मैं फ़राह बोल रही हूँ। मुझे दो सलवार सूट चाहिए, चौबीस दिसंबर तक। एडवांस एक हज़ार दे दिया है।"


def hindi_note() -> Path:
    import boto3

    r = boto3.client("polly", region_name=config.AWS_REGION).synthesize_speech(
        Text=HINDI, VoiceId="Kajal", Engine="neural", LanguageCode="hi-IN", OutputFormat="mp3"
    )
    path = ROOT / "out" / "smoke-hi.mp3"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(r["AudioStream"].read())
    return path


def read(text: str, kind: str, language: str | None = None) -> None:
    t0 = time.time()
    d = extract_order(
        make_client(), shop=demo_shop(), today=DEMO_TODAY, text=text, kind=kind, detected_language=language
    )
    items = [(i["qty"], i["type"]) for i in d["items"]]
    print(f"   {time.time() - t0:.0f}s: {d['customer']['name']['value']}, {items}, "
          f"delivery {d['delivery_date']['value']}, flagged {d['uncertain_fields']}")  # fmt: skip


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", help="a voice note file instead of the Polly one")
    a = ap.parse_args()
    bad = 0
    print(f"AI: {config.LLM_PROVIDER} {config.EXTRACT_MODEL}")
    try:
        read((ROOT / "eval/samples/te_sneha_blouse.txt").read_text(encoding="utf-8"), "text")
        print("✅ reads a Telugu message")
    except Exception as e:  # noqa: BLE001 - report every provider, then exit 1
        bad += 1
        print(f"❌ {type(e).__name__}: {str(e)[:300]}")
    print(f"Speech-to-text: {config.STT_PROVIDER}")
    try:
        path = Path(a.voice) if a.voice else hindi_note()
        t0 = time.time()
        tr = transcribe_file(path)
        print(f"✅ {path.name}, {time.time() - t0:.0f}s, {tr['language']}: {tr['text']}")
        if not bad:
            read(tr["text"], "voice", tr["language"])
            print("✅ voice note → order")
    except Exception as e:  # noqa: BLE001
        bad += 1
        print(f"❌ {type(e).__name__}: {str(e)[:300]}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
