"""One command to check the whole deployed app before submitting. Prints ✅ / ⚠️ / ❌ per check, with a fix.

    python scripts/check_aws.py --pin 1234                # everything, against the deployed stack
    python scripts/check_aws.py --pin 1234 --no-voice     # skip the Polly -> Transcribe voice test (~1 min)
    python scripts/check_aws.py --url http://localhost:8787   # API checks only, against dev_server.py

Run `python scripts/seed_demo.py --reset` first so the demo numbers match. Leaves only drafts behind
(drafts aren't orders until confirmed), except the morning plan, which it rebuilds for today.
"""

import argparse
import json
import time
import traceback
import urllib.error
import urllib.request

import _bootstrap  # noqa: F401
from seasonrush import config

RESULTS: list[tuple[str, str, str]] = []
VOICE_TEXT = "नमस्ते भैया, मैं फ़राह बोल रही हूँ। मुझे दो सलवार सूट चाहिए, चौबीस दिसंबर तक। एडवांस एक हज़ार दे दिया है।"


def ok(name, detail=""):
    RESULTS.append(("✅", name, detail))
    print(f"✅ {name}  {detail}")


def warn(name, detail):
    RESULTS.append(("⚠️", name, detail))
    print(f"⚠️  {name}  {detail}")


def bad(name, detail):
    RESULTS.append(("❌", name, detail))
    print(f"❌ {name}  {detail}")


def check(name):
    """Decorator: run a check, turn any exception into ❌ with the error, keep going."""

    def wrap(fn):
        def run(*a, **k):
            try:
                return fn(*a, **k)
            except Exception as e:  # noqa: BLE001
                bad(name, f"{type(e).__name__}: {str(e)[:300]}")
                if "-v" in __import__("sys").argv:
                    traceback.print_exc()
                return None

        return run

    return wrap


class Api:
    def __init__(self, base: str, pin: str):
        self.base, self.pin = base.rstrip("/"), pin

    def __call__(self, method: str, path: str, body: dict | None = None, pin: str | None = None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.base + path,
            data=data,
            method=method,
            headers={"content-type": "application/json", "x-pin": self.pin if pin is None else pin},
        )
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, {"error": e.read().decode(errors="replace")[:300]}

    def ok(self, method, path, body=None):
        code, b = self(method, path, body)
        if code != 200:
            raise RuntimeError(f"{method} {path} -> HTTP {code}: {b.get('error')}")
        return b

    def wait(self, oid: str, limit: float = 300) -> dict:
        t0, rec = time.time(), {}
        while time.time() - t0 < limit:
            rec = self.ok("GET", f"/orders/{oid}")["order"]
            if rec.get("stage") in ("ready", "failed"):
                break
            time.sleep(2)
        rec["_seconds"] = round(time.time() - t0)
        return rec


# ---------- AWS-side checks (need credentials) ----------


@check("AWS credentials")
def c_identity():
    import boto3

    ident = boto3.client("sts", region_name=config.AWS_REGION).get_caller_identity()
    ok("AWS credentials", f"account …{ident['Account'][-4:]}, region {config.AWS_REGION}")
    return True


@check("Stack deployed")
def c_stack() -> dict:
    import boto3

    st = boto3.client("cloudformation", region_name=config.AWS_REGION).describe_stacks(
        StackName=config.STACK_NAME
    )["Stacks"][0]
    outs = {o["OutputKey"]: o["OutputValue"] for o in st.get("Outputs", [])}
    status = st["StackStatus"]
    if status.endswith("_COMPLETE") and "ROLLBACK" not in status:
        ok("Stack deployed", f"{config.STACK_NAME} {status}")
    else:
        bad("Stack deployed", f"{status}: open CloudFormation → Events for the first red line, fix, redeploy")
    for k in ("ApiUrl", "AppUrl", "InboxBucketName", "StateMachineArn"):
        if k not in outs:
            bad("Stack outputs", f"missing {k}: redeploy with the latest code")
    return outs


@check(f"Claude structured output ({config.LLM_PROVIDER})")
def c_bedrock():
    from seasonrush.extract import make_client

    for model in dict.fromkeys([config.EXTRACT_MODEL, config.MESSAGE_MODEL]):
        r = make_client().messages.create(
            model=model,
            max_tokens=1000,
            output_config={
                "effort": "low",
                "format": {
                    "type": "json_schema",
                    "schema": {
                        "type": "object",
                        "properties": {"qty": {"type": "integer"}},
                        "required": ["qty"],
                        "additionalProperties": False,
                    },
                },
            },
            messages=[{"role": "user", "content": "రెండు బ్లౌజులు: how many?"}],
        )
        text = next((b.text for b in r.content if b.type == "text"), "")
        ok(f"Claude structured output ({config.LLM_PROVIDER})", f"{model} -> {text}")


@check("Polly: Hindi voice")
def c_polly():
    import boto3

    polly = boto3.client("polly", region_name=config.AWS_REGION)
    for lang, (voice, engine, code) in config.POLLY_VOICES.items():
        audio = polly.synthesize_speech(
            Text="नमस्ते" if lang == "hi" else "Good morning",
            VoiceId=voice,
            Engine=engine,
            LanguageCode=code,
            OutputFormat="mp3",
        )["AudioStream"].read()
        ok(f"Polly: {lang} voice", f"{voice} {engine} {code}, {len(audio)} bytes")


@check("Morning schedule (EventBridge Scheduler)")
def c_schedule():
    import boto3

    sch = boto3.client("scheduler", region_name=config.AWS_REGION)
    found = [s for s in sch.list_schedules()["Schedules"] if "Morning" in s["Name"]]
    if not found:
        return bad("Morning schedule", "no schedule with 'Morning' in its name: redeploy")
    s = sch.get_schedule(Name=found[0]["Name"], GroupName=found[0].get("GroupName", "default"))
    detail = f"{s['ScheduleExpression']} {s.get('ScheduleExpressionTimezone', '')} {s['State']}"
    (ok if s["State"] == "ENABLED" else bad)("Morning schedule (EventBridge Scheduler)", detail)


@check("S3 privacy: uploads expire")
def c_s3(bucket: str):
    import boto3

    s3 = boto3.client("s3", region_name=config.AWS_REGION)
    rules = s3.get_bucket_lifecycle_configuration(Bucket=bucket)["Rules"]
    days = {r.get("Filter", {}).get("Prefix", r.get("Prefix")): r["Expiration"]["Days"] for r in rules}
    (ok if days.get("inbox/") == 30 else bad)("S3 privacy: uploads expire", f"{days}")
    pab = s3.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
    (ok if all(pab.values()) else bad)("S3 privacy: bucket not public", str(pab))


@check("App on CloudFront")
def c_app(app_url: str, api_url: str):
    with urllib.request.urlopen(app_url, timeout=20) as r:
        html = r.read().decode(errors="replace")
    if "Season Rush" not in html and '<div id="root"' not in html:
        return bad("App on CloudFront", "page loads but isn't the app: rebuild web/ then redeploy")
    ok("App on CloudFront", app_url)
    with urllib.request.urlopen(app_url.rstrip("/") + "/config.json", timeout=20) as r:
        cfg = json.loads(r.read())
    (ok if cfg.get("apiUrl", "").rstrip("/") == api_url.rstrip("/") else bad)(
        "App knows the API URL", f"config.json apiUrl={cfg.get('apiUrl')}"
    )
    with urllib.request.urlopen(app_url.rstrip("/") + "/manifest.webmanifest", timeout=20) as r:
        man = json.loads(r.read())
    (ok if man.get("share_target") else bad)(
        "WhatsApp Share target in manifest", str(man.get("share_target", {}).get("action"))
    )
    with urllib.request.urlopen(app_url.rstrip("/") + "/some/deep/link", timeout=20) as r:
        (ok if r.status == 200 else bad)("Deep links load the app", f"HTTP {r.status}")


# ---------- API checks (also work against dev_server.py) ----------


@check("PIN protects the API")
def c_pin(api: Api, pin: str):
    if not pin:
        return warn(
            "PIN protects the API", "no --pin given: deploy with -c pin=XXXX so strangers can't use it"
        )
    code, _ = api("GET", "/shop", pin="0000-wrong")
    (ok if code == 401 else bad)("PIN protects the API", f"wrong PIN -> HTTP {code}")


@check("Demo data")
def c_demo(api: Api):
    shop = api.ok("GET", "/shop")
    orders = api.ok("GET", "/orders")["orders"]
    detail = f"{shop['shop']['name']}, today={shop['today']}, {len(orders)} open orders"
    if shop["today"] != "2026-12-17" or len(orders) < 20:
        warn(
            "Demo data",
            detail + ": for the video, deploy with -c demoToday=2026-12-17 and run seed_demo.py --reset",
        )
    else:
        ok("Demo data", detail)
    return shop


@check("Text order → Claude → capacity verdict")
def c_text(api: Api):
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "eval/samples/te_sneha_blouse.txt").read_text(
        encoding="utf-8"
    )
    oid = api.ok("POST", "/ingest", {"text": text})["orderId"]
    rec = api.wait(oid)
    if rec.get("stage") != "ready":
        return bad(
            "Text order", f"stage={rec.get('stage')} error={rec.get('error')}: see Step Functions console"
        )
    d, v = rec["draft"], rec["verdict"]
    ok(
        "Text order → Claude → capacity verdict",
        f"{rec['_seconds']}s: {d['customer']['name']['value']}, "
        f"{[(i['qty'], i['type']) for i in d['items']]}, delivery {d['delivery_date']['value']}",
    )
    quotes = sum(1 for m in d["measurements"] if m.get("source"))
    (ok if quotes == len(d["measurements"]) and d["measurements"] else warn)(
        "Every measurement has its quote", f"{quotes}/{len(d['measurements'])}"
    )
    story = not v.get("fits") and v.get("suggested_date") == "2026-12-25"
    (ok if story else warn)(
        "Demo story: not by 22 Dec, offer 25 Dec",
        (v.get("text") or "")[:160] + ("" if story else "  (reseed: seed_demo.py --reset)"),
    )
    if v.get("suggested_date"):
        v2 = api.ok("POST", "/check", {"orderId": oid, "delivery_date": v["suggested_date"]})["verdict"]
        (ok if v2["fits"] else bad)("Offered date really fits", f"{v['suggested_date']} fits={v2['fits']}")


@check(f"Voice note: Polly → S3 → {config.STT_PROVIDER} → Claude")
def c_voice(api: Api):
    import boto3

    audio = (
        boto3.client("polly", region_name=config.AWS_REGION)
        .synthesize_speech(
            Text=VOICE_TEXT, VoiceId="Kajal", Engine="neural", LanguageCode="hi-IN", OutputFormat="mp3"
        )["AudioStream"]
        .read()
    )
    up = api.ok("POST", "/uploads", {"filename": "check-voice.mp3", "contentType": "audio/mpeg"})
    put = urllib.request.Request(up["url"], data=audio, method="PUT", headers={"content-type": "audio/mpeg"})
    urllib.request.urlopen(put, timeout=60).close()
    oid = api.ok("POST", "/ingest", {"key": up["key"]})["orderId"]
    rec = api.wait(oid, 400)
    if rec.get("stage") != "ready":
        return bad(
            "Voice note", f"stage={rec.get('stage')} error={rec.get('error')}: see Step Functions console"
        )
    d = rec["draft"]
    items = [(i["qty"], i["type"]) for i in d["items"]]
    good = (
        d["customer"]["language"] == "hi"
        and items == [(2, "salwar_suit")]
        and (d["delivery_date"] or {}).get("value") == "2026-12-24"
    )
    (ok if good else warn)(
        f"Voice note: Polly → S3 → {config.STT_PROVIDER} → Claude",
        f"{rec['_seconds']}s, heard: {(rec.get('transcript') or '')[:90]!r} -> {d['customer']['language']}, "
        f"{items}, {(d['delivery_date'] or {}).get('value')}",
    )


@check("Today + Season Pulse")
def c_today(api: Api):
    t = api.ok("GET", "/today")
    ok(
        "Today list",
        f"{len(t['items'])} jobs, {t['hours_planned']}/{t['capacity']} h, money this week ₹{t['money_week']['total']}",
    )
    days = api.ok("GET", "/pulse")["days"]
    ok("Season Pulse", " ".join(f"{d['day'][8:]}:{d['status'][:4]}" for d in days[:10]))
    return t


@check("Morning plan (Claude + Polly)")
def c_morning(api: Api, lang: str):
    before = (api.ok("GET", "/today").get("morning") or {}).get("generated_at")
    api.ok("POST", "/morning")
    t0, m = time.time(), None
    while time.time() - t0 < 150:
        m = api.ok("GET", "/today").get("morning")
        if m and m.get("generated_at") != before:
            break
        time.sleep(3)
    else:
        return bad("Morning plan", "not ready after 150 s: CloudWatch → /aws/lambda/…Morning… logs")
    detail = f"{round(time.time() - t0)}s, by {m['by']}, {m['lang']}: {m['summary'][:110]}"
    (ok if m["by"] == "claude" else warn)(
        "Morning plan written",
        detail
        + ("" if m["by"] == "claude" else "  (Claude failed → template; check the morning Lambda log)"),
    )
    if lang == "te":
        return ok("Morning audio", "Telugu shop: text only (Polly has no Telugu voice), as designed")
    if not m.get("audio_url"):
        return bad(
            "Morning audio",
            "no audio for a hi/en shop: check polly:SynthesizeSpeech in the morning Lambda log",
        )
    with urllib.request.urlopen(m["audio_url"], timeout=30) as r:
        size = len(r.read())
    (ok if size > 1000 else bad)("Morning audio", f"MP3 {size} bytes, plays from a presigned link")


@check("Morning plan in Hindi (the video plays this audio)")
def c_morning_hindi(api: Api, lang0: str):
    """Switch the shop to Hindi for one morning plan, then put the language back."""
    api.ok("PUT", "/shop", {"language": "hi"})
    try:
        time.sleep(1.1)  # generated_at has 1 s resolution
        c_morning(api, "hi")
    finally:
        api.ok("PUT", "/shop", {"language": lang0})
        api.ok("POST", "/morning")  # rebuild today's plan in the shop's own language


@check("Customer message (notify)")
def c_notify(api: Api):
    orders = [o for o in api.ok("GET", "/orders")["orders"] if o["status"] not in ("draft",)]
    if not orders:
        return warn("Customer message", "no orders: run seed_demo.py --reset")
    o = orders[-1]
    r = api.ok("POST", f"/orders/{o['orderId']}/notify", {"event": "ready"})
    good = r["by"] == "claude" and r["link"].startswith("https://wa.me/")
    (ok if good else warn)(
        "Customer message (notify)",
        f"{o['customer']} ({r['lang']}), by {r['by']}: {r['text'][:100]}",
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pin", default="")
    ap.add_argument("--url", help="API only, e.g. http://localhost:8787 (skips the AWS-side checks)")
    ap.add_argument("--no-voice", action="store_true")
    ap.add_argument("-v", action="store_true", help="print tracebacks")
    a = ap.parse_args()

    if a.url:
        api_url = a.url
    else:
        if not c_identity():
            print("\nNo working AWS credentials: run `aws configure` (or `aws sso login`) and try again.")
            return 1
        outs = c_stack() or {}
        api_url = outs.get("ApiUrl")
        c_bedrock()
        c_polly()
        c_schedule()
        if outs.get("InboxBucketName"):
            c_s3(outs["InboxBucketName"])
        if outs.get("AppUrl") and api_url:
            c_app(outs["AppUrl"], api_url)
        if not api_url:
            return summary()
    api = Api(api_url, a.pin)
    c_pin(api, a.pin)
    shop = c_demo(api) or {}
    c_text(api)
    if not a.url and not a.no_voice:
        c_voice(api)
    c_today(api)
    lang0 = (shop.get("shop") or {}).get("language", "te")
    c_morning(api, lang0)
    if lang0 != "hi":
        c_morning_hindi(api, lang0)
    c_notify(api)
    return summary()


def summary() -> int:
    n = {s: sum(1 for r in RESULTS if r[0] == s) for s in ("✅", "⚠️", "❌")}
    print(f"\n{n['✅']} passed, {n['⚠️']} warnings, {n['❌']} failed")
    for s, name, detail in RESULTS:
        if s != "✅":
            print(f"  {s} {name}: {detail}")
    return 1 if n["❌"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
