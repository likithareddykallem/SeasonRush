"""Measure extraction accuracy on the eval set (today fixed to 2026-12-17).

    python scripts/eval_extraction.py                       # every sample in eval/ and eval/private/
    python scripts/eval_extraction.py --only te_             # name filter
    python scripts/eval_extraction.py --model anthropic.claude-sonnet-5-5
    python scripts/eval_extraction.py --write               # also write eval/RESULTS.md for the README

Samples: eval/samples/<name>.(txt|ogg|opus|m4a|mp3|jpg|png...) with eval/expected/<name>.json.
Real voice notes / photos go in eval/private/samples + eval/private/expected (gitignored).
Audio goes through Amazon Transcribe first (needs the deployed stack).
"""

import argparse
import json
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

import _bootstrap  # noqa: F401
import anthropic
from seasonrush import config
from seasonrush.extract import ExtractionError, extract_order, make_client
from seasonrush.seed import DEMO_TODAY, demo_shop
from seasonrush.transcribe import MEDIA_FORMATS

ROOT = Path(__file__).resolve().parents[1]
IMAGES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
ALIASES = {"chest": "bust", "bust": "bust", "sleeve": "sleeve", "arm": "sleeve", "height": "length"}
FIELDS = [
    "customer_name",
    "phone",
    "language",
    "items",
    "measurements",
    "delivery_date",
    "trial_date",
    "price",
    "advance_paid",
]


def canon(name: str) -> str:
    n = name.lower().strip()
    for k, v in ALIASES.items():
        if k in n:
            return v
    for k in ("waist", "hip", "shoulder", "neck", "length"):
        if k in n:
            return k
    return n


def score(draft: dict, exp: dict) -> dict[str, bool]:
    """Per-field right/wrong. `null` expected means the model must also say null (no inventing)."""
    r = {}
    name = (draft["customer"]["name"] or {}).get("value") or ""
    want = exp["customer_name"]
    r["customer_name"] = (want or "").lower() in name.lower() if want else not name
    phone = "".join(c for c in ((draft["customer"]["phone"] or {}).get("value") or "") if c.isdigit())[-10:]
    r["phone"] = phone == (exp["phone"] or "")
    r["language"] = draft["customer"]["language"] == exp["language"]
    got_items = sorted(t for i in draft["items"] for t in [i["type"]] * (i["qty"] or 1))
    r["items"] = got_items == sorted(exp["items"])
    got_m = {
        canon(m["name"]): (m["value"] / 2.54 if m["unit"] == "cm" else m["value"])
        for m in draft["measurements"]
    }
    exp_m = {canon(k): v for k, v in exp["measurements"].items()}
    r["measurements"] = set(got_m) == set(exp_m) and all(abs(got_m[k] - v) < 0.26 for k, v in exp_m.items())
    for f in ("delivery_date", "trial_date", "price", "advance_paid"):
        r[f] = (draft[f] or {}).get("value") == exp[f]
    return r


def find_cases(only: str) -> list[tuple[str, Path, dict]]:
    cases = []
    for base in (ROOT / "eval", ROOT / "eval" / "private"):
        for exp_path in sorted((base / "expected").glob(f"{only}*.json")):
            matches = [p for p in (base / "samples").glob(f"{exp_path.stem}.*")]
            if not matches:
                print(f"skip {exp_path.stem}: no sample file")
                continue
            tag = "private/" if base.name == "private" else ""
            cases.append((tag + exp_path.stem, matches[0], json.loads(exp_path.read_text(encoding="utf-8"))))
    return cases


def load_input(path: Path) -> dict:
    ext = path.suffix.lower()
    if ext in IMAGES:
        return {"images": [(path.read_bytes(), IMAGES[ext])], "kind": "photo", "text": None}
    if ext in MEDIA_FORMATS:
        import boto3
        from aws_helpers import inbox_bucket
        from seasonrush.transcribe import transcribe, upload_key

        bucket, key = inbox_bucket(), upload_key(path.name)
        s3 = boto3.client("s3", region_name=config.AWS_REGION)
        s3.upload_file(str(path), bucket, key)
        tr = transcribe(
            bucket,
            key,
            transcribe_client=boto3.client("transcribe", region_name=config.AWS_REGION),
            s3_client=s3,
        )
        return {"text": tr["text"], "kind": "voice", "detected_language": tr["language"], "images": []}
    return {"text": path.read_text(encoding="utf-8"), "kind": "text", "images": []}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--model", default=config.EXTRACT_MODEL)
    ap.add_argument("--write", action="store_true", help="write eval/RESULTS.md")
    a = ap.parse_args()
    client, shop = make_client(), demo_shop()
    totals: dict[str, list[bool]] = defaultdict(list)
    rows, times = [], []
    for name, path, exp in find_cases(a.only):
        t0 = time.time()
        try:
            inp = load_input(path)
            draft = extract_order(
                client, shop=shop, today=DEMO_TODAY, known_customers=[], model=a.model, **inp
            )
        except ExtractionError as e:
            print(f"✗ {name}: {e}")
            rows.append((name, path.suffix, None, str(e)))
            continue
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
            print(f"Bedrock call failed: {e}. Run scripts/smoke_bedrock.py first.")
            return 1
        times.append(time.time() - t0)
        res = score(draft, exp)
        for k, v in res.items():
            totals[k].append(v)
        bad = [k for k, v in res.items() if not v]
        flagged = set(draft.get("uncertain_fields", []))
        print(
            f"{'✓' if not bad else '✗'} {name} ({times[-1]:.0f}s)"
            + (f"  wrong: {', '.join(bad)}" if bad else "")
        )
        for k in bad:
            got = (
                draft["customer"].get(k.replace("customer_", ""))
                if k.startswith("customer_")
                else draft.get(k)
            )
            print(f"     {k}: expected {exp.get(k)!r}, got {json.dumps(got, ensure_ascii=False)[:160]}")
        rows.append((name, path.suffix, res, ", ".join(sorted(flagged))))

    print("\nField accuracy:")
    for k in FIELDS:
        v = totals.get(k, [])
        if v:
            print(f"  {k:<14} {sum(v)}/{len(v)}")
    allv = [x for v in totals.values() for x in v]
    if not allv:
        return 1
    pct = 100 * sum(allv) / len(allv)
    perfect = sum(1 for r in rows if r[2] and all(r[2].values()))
    print(
        f"  {'ALL FIELDS':<14} {sum(allv)}/{len(allv)} ({pct:.0f}%)   messages fully right: {perfect}/{len(rows)}"
    )
    if a.write:
        write_results(a.model, rows, totals, pct, perfect, times)
    return 0


def write_results(model, rows, totals, pct, perfect, times) -> None:
    lines = [
        "# Extraction accuracy",
        "",
        (
            f"Run on {date.today().isoformat()} with `{model}` (effort `{config.EXTRACT_EFFORT}`), "
            f"{len(rows)} messages, today fixed to {DEMO_TODAY}. Generated by `scripts/eval_extraction.py --write`."
        ),
        "",
        f"**{pct:.0f}% of fields right; {perfect}/{len(rows)} messages fully right.** "
        f"Median time per message: {sorted(times)[len(times) // 2]:.0f}s."
        if times
        else "",
        "",
        "| Field | Right |",
        "|---|---|",
        *[f"| {k} | {sum(totals[k])}/{len(totals[k])} |" for k in FIELDS if totals.get(k)],
        "",
        "| Message | Input | Wrong fields | Flagged for the tailor (⚠️) |",
        "|---|---|---|---|",
    ]
    for name, ext, res, extra in rows:
        wrong = "error: " + extra if res is None else (", ".join(k for k, v in res.items() if not v) or "—")
        lines.append(f"| {name} | {ext} | {wrong} | {extra if res else ''} |")
    lines += [
        "",
        "A field counts as right only if it matches exactly (measurements within ¼ inch). A `null` answer is",
        "right only when the message really doesn't say it: inventing a value counts as wrong.",
    ]
    out = ROOT / "eval" / "RESULTS.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    raise SystemExit(main())
