"""Day 1 Milestone: message -> draft order -> capacity verdict, from the terminal.

    python scripts/ingest_local.py eval/samples/te_sneha_blouse.txt
    python scripts/ingest_local.py ~/Downloads/voice-note.opus      # needs the deployed stack (S3 + Transcribe)
    python scripts/ingest_local.py slip.jpg                         # handwritten measurement slip
    python scripts/ingest_local.py note.txt --real-today            # use today's date instead of the demo date

The capacity check runs against the demo shop's busy-season orders (seasonrush/seed.py).
"""

import argparse
import json
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import _bootstrap  # noqa: F401
import anthropic
import boto3
from seasonrush import config
from seasonrush.capacity import check_new_order, explain
from seasonrush.extract import ExtractionError, extract_order, make_client, to_order
from seasonrush.seed import DEMO_TODAY, demo_orders, demo_shop
from seasonrush.transcribe import MEDIA_FORMATS, transcribe, upload_key

IMAGES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
ROOT = Path(__file__).resolve().parents[1]


def show_field(name: str, f: dict | None, uncertain: list[str]) -> None:
    if not f:
        return
    mark = "  ⚠️" if name in uncertain else ""
    src = f"   ← “{f['source']}”" if f.get("source") else ""
    print(f"  {name:<14} {f.get('value')!s:<16}{src}{mark}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument(
        "--real-today", action="store_true", help="use today's date (default: demo date 2026-12-17)"
    )
    args = ap.parse_args()
    path = Path(args.path).expanduser()
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date() if args.real_today else DEMO_TODAY
    shop, orders = demo_shop(), demo_orders()
    ext = path.suffix.lower()
    t0 = time.time()

    text, images, kind, lang = None, [], "text", None
    if ext in MEDIA_FORMATS:
        from aws_helpers import inbox_bucket

        bucket = inbox_bucket()
        key = upload_key(path.name)
        s3 = boto3.client("s3", region_name=config.AWS_REGION)
        s3.upload_file(str(path), bucket, key)
        print(f"🎙️  Listening… (s3://{bucket}/{key})")
        tr = transcribe(
            bucket,
            key,
            transcribe_client=boto3.client("transcribe", region_name=config.AWS_REGION),
            s3_client=s3,
        )
        text, kind, lang = tr["text"], "voice", tr["language"]
        print(f"   language={lang} (score {tr['language_score']})\n   transcript: {text}\n")
    elif ext in IMAGES:
        images, kind = [(path.read_bytes(), IMAGES[ext])], "photo"
        print("📷 Reading the photo…")
    else:
        text = path.read_text(encoding="utf-8")
        print(f"💬 Message:\n{text.strip()}\n")

    print("🧵 Extracting the order…")
    try:
        draft = extract_order(
            make_client(),
            shop=shop,
            today=today,
            text=text,
            images=images,
            kind=kind,
            detected_language=lang,
            known_customers=[o.customer for o in orders],
        )
    except ExtractionError as e:
        print(f"❌ {e}")
        return 1
    except anthropic.APIStatusError as e:
        print(f"❌ Bedrock returned HTTP {e.status_code}: {e.message}")
        print("   Run scripts/smoke_bedrock.py: check AWS credentials, BEDROCK_REGION and Model access.")
        return 1
    except anthropic.APIConnectionError as e:
        print(f"❌ Could not reach Bedrock: {e}")
        return 1

    unc = draft["uncertain_fields"]
    c = draft["customer"]
    print("\nDRAFT ORDER  (⚠️ = tailor must confirm)")
    show_field("customer", c["name"], [u.replace("customer.", "") for u in unc if u.startswith("customer.")])
    show_field("phone", c["phone"], [u.replace("customer.", "") for u in unc if u.startswith("customer.")])
    print(f"  {'language':<14} {c['language']}")
    for i, it in enumerate(draft["items"]):
        print(
            f"  item[{i}]        {it['qty']} × {it['type']}  {it['notes']}   ← “{it['source']}”"
            + ("  ⚠️" if f"items[{i}]" in unc else "")
        )
    for i, m in enumerate(draft["measurements"]):
        print(
            f"    {m['name']:<12} {m['value']} {m['unit']}   ← “{m['source']}”"
            + ("  ⚠️" if f"measurements[{i}]" in unc else "")
        )
    for name in ("delivery_date", "trial_date", "price", "advance_paid"):
        show_field(name, draft[name], unc)
    for chk in draft["checks"]:
        print(f"  ⚠️ {chk['field']}: {chk['problem']}")
    for q in draft["questions_for_tailor"]:
        print(f"  ❓ {q}")

    conv = to_order(draft)
    print("\n📅 Can we take it?")
    if conv.order is None:
        print(f"  Can't check yet: missing {', '.join(conv.missing)}.")
        verdict = None
    else:
        verdict = check_new_order(shop, orders, conv.order, today)
        print(("  ✅ " if verdict.fits else "  ⚠️ ") + explain(verdict))
    print(f"\n(done in {time.time() - t0:.1f}s)")

    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    p = out / f"{time.strftime('%Y%m%d-%H%M%S')}-{path.stem}.json"
    p.write_text(
        json.dumps(
            {
                "input": str(path),
                "kind": kind,
                "language": lang,
                "text": text,
                "draft": draft,
                "verdict": verdict.to_dict() if verdict else None,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"saved {p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
