"""Day 2 Milestone check against the deployed API: text message -> draft -> verdict, over HTTP.

    python scripts/smoke_api.py --pin 1234
    python scripts/smoke_api.py --pin 1234 --file eval/private/voice-note.opus   # voice through Transcribe
    python scripts/smoke_api.py --url http://localhost:8787                      # the local dev server

Reads ApiUrl from the stack unless --url is given.
"""

import argparse
import json
import mimetypes
import time
import urllib.request
from pathlib import Path

import _bootstrap  # noqa: F401

SAMPLE = Path(__file__).resolve().parents[1] / "eval" / "samples" / "te_sneha_blouse.txt"
mimetypes.add_type("audio/ogg", ".opus")


def request(method: str, url: str, pin: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        url, data=data, method=method, headers={"content-type": "application/json", "x-pin": pin}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"❌ {method} {url} -> HTTP {e.code}: {e.read().decode(errors='replace')}") from e


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", help="API base URL (default: the stack's ApiUrl output)")
    ap.add_argument("--pin", default="")
    ap.add_argument("--file", help="voice note or photo to upload instead of the text sample")
    args = ap.parse_args()
    if args.url:
        base = args.url.rstrip("/")
    else:
        from aws_helpers import stack_output

        base = stack_output("ApiUrl").rstrip("/")
    print(f"API {base}")
    shop = request("GET", f"{base}/shop", args.pin)
    print(f"✅ GET /shop -> {shop['shop']['name']}, today={shop['today']}")

    t0 = time.time()
    if args.file:
        path = Path(args.file)
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        up = request("POST", f"{base}/uploads", args.pin, {"filename": path.name, "contentType": ctype})
        put = urllib.request.Request(
            up["url"], data=path.read_bytes(), method="PUT", headers={"content-type": ctype}
        )
        urllib.request.urlopen(put, timeout=60).close()
        print(f"✅ uploaded {path.name} -> {up['key']}")
        oid = request("POST", f"{base}/ingest", args.pin, {"key": up["key"]})["orderId"]
    else:
        oid = request("POST", f"{base}/ingest", args.pin, {"text": SAMPLE.read_text(encoding="utf-8")})[
            "orderId"
        ]
    print(f"✅ POST /ingest -> {oid}")

    stage = None
    while time.time() - t0 < 360:
        rec = request("GET", f"{base}/orders/{oid}", args.pin)["order"]
        if rec.get("stage") != stage:
            stage = rec.get("stage")
            print(f"   {time.time() - t0:5.1f}s  {stage}")
        if stage in ("ready", "failed"):
            break
        time.sleep(2)
    if stage != "ready":
        print(f"❌ ingest ended as {stage}: {rec.get('error')}")
        print("   Step Functions console -> IngestWorkflow -> this execution shows which step failed.")
        return 1
    d = rec["draft"]
    print(f"✅ draft: {d['customer']['name']['value']}, {[(i['qty'], i['type']) for i in d['items']]}, "
          f"delivery {d['delivery_date']['value']}  ⚠️ {d['uncertain_fields']}")  # fmt: skip
    print(f"📅 {rec['verdict'].get('text') or rec['verdict']}")
    if rec["verdict"].get("suggested_date"):
        v = request(
            "POST",
            f"{base}/check",
            args.pin,
            {"orderId": oid, "delivery_date": rec["verdict"]["suggested_date"]},
        )
        print(f"✅ POST /check {rec['verdict']['suggested_date']} -> fits={v['verdict']['fits']}")
    print(f"(left as a draft; confirm it in the app. {time.time() - t0:.0f}s total)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
