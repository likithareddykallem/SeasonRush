"""Measure extraction accuracy on eval/samples against eval/expected (today fixed to 2026-12-17).

python scripts/eval_extraction.py              # text samples
python scripts/eval_extraction.py --only te_    # name filter
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import _bootstrap  # noqa: F401
import anthropic
from seasonrush.extract import ExtractionError, extract_order, make_client
from seasonrush.seed import DEMO_TODAY, demo_shop

ROOT = Path(__file__).resolve().parents[1]
ALIASES = {"chest": "bust", "bust": "bust", "sleeve": "sleeve", "arm": "sleeve", "height": "length"}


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
    r = {}
    name = (draft["customer"]["name"] or {}).get("value") or ""
    r["customer_name"] = (
        (exp["customer_name"] or "").lower() in name.lower() if exp["customer_name"] else not name
    )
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    client, shop = make_client(), demo_shop()
    totals: dict[str, list[bool]] = defaultdict(list)
    for exp_path in sorted((ROOT / "eval/expected").glob(f"{a.only}*.json")):
        sample = ROOT / "eval/samples" / f"{exp_path.stem}.txt"
        if not sample.exists():
            print(
                f"skip {exp_path.stem}: only .txt samples are scored here (add audio via ingest_local first)"
            )
            continue
        exp = json.loads(exp_path.read_text(encoding="utf-8"))
        try:
            draft = extract_order(
                client, shop=shop, today=DEMO_TODAY, text=sample.read_text(encoding="utf-8"), kind="text"
            )
        except ExtractionError as e:
            print(f"✗ {exp_path.stem}: {e}")
            continue
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
            print(f"Bedrock call failed: {e}. Run scripts/smoke_bedrock.py first.")
            return 1
        res = score(draft, exp)
        for k, v in res.items():
            totals[k].append(v)
        bad = [k for k, v in res.items() if not v]
        print(f"{'✓' if not bad else '✗'} {exp_path.stem}" + (f"  wrong: {', '.join(bad)}" if bad else ""))
    print("\nField accuracy:")
    for k, v in totals.items():
        print(f"  {k:<14} {sum(v)}/{len(v)}")
    allv = [x for v in totals.values() for x in v]
    if allv:
        print(f"  {'ALL FIELDS':<14} {sum(allv)}/{len(allv)} ({100 * sum(allv) / len(allv):.0f}%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
