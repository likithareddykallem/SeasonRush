"""Run the Season Rush API on your laptop, so the web app works without deploying.

    python scripts/dev_server.py --fake        # no AWS at all: canned Claude answer + transcript
    python scripts/dev_server.py               # real Claude on Bedrock (your AWS credentials);
                                               # voice notes also need the deployed bucket
Then in web/:  npm run dev   (the app talks to http://localhost:8787 by default)

Data lives in memory and is seeded with the demo shop's busy-season orders on the demo date.
"""

import argparse
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

import _bootstrap  # noqa: F401
from seasonrush import api
from seasonrush.pipeline import Deps, ensure_shop, run_inline, run_morning
from seasonrush.seed import DEMO_TODAY, demo_orders
from seasonrush.store import MemoryStore, order_to_dict

PORT = 8787
ROUTES = [(m, p, re.compile("^" + p.replace("{id}", "(?P<id>[^/]+)") + "$")) for m, p in
          (r.split(" ", 1) for r in api.ROUTES)]  # fmt: skip
FAKE_TRANSCRIPT = "నా పేరు స్నేహ. డిజైనర్ బ్లౌజ్ ఒకటి కావాలి, ఈ నెల 22 కి కావాలి. చాతీ 34, నడుము 28. 1800 అన్నారు, 500 అడ్వాన్స్ GPay చేశాను. నా నంబర్ 9876543210"


def build_deps(fake: bool, real_today: bool) -> tuple[Deps, dict]:
    store = MemoryStore()
    for o in demo_orders():
        store.put_record(order_to_dict(o))
    ensure_shop(store)
    blobs: dict[str, bytes] = {}

    if real_today:
        from seasonrush.aws_deps import today
    else:

        def today():
            return DEMO_TODAY

    def speak(text: str, lang: str) -> bytes | None:
        return None  # fake mode: no voice, the app shows the text

    if fake:
        from tests.fakes import SNEHA, FakeClaude

        class DevFake(FakeClaude):
            """Extraction gets the canned order; messages get an error, so the templates are used."""

            def create(self, **kwargs):
                if "format" not in kwargs.get("output_config", {}):
                    raise RuntimeError("fake mode: use the template")
                time.sleep(2)  # so the progress line is visible
                return super().create(**kwargs)

        def claude():
            return DevFake(SNEHA)

        def transcribe(key):
            time.sleep(2)
            return {"text": FAKE_TRANSCRIPT, "language": "te-IN"}
    else:
        import boto3
        from seasonrush import config
        from seasonrush.extract import make_client
        from seasonrush.keys import api_key
        from seasonrush.stt_sarvam import transcribe_bytes
        from seasonrush.transcribe import transcribe as aws_transcribe

        client = make_client()

        def claude():
            return client

        def speak(text: str, lang: str) -> bytes | None:
            voice = config.POLLY_VOICES.get(lang)
            if not voice:
                return None
            polly = boto3.client("polly", region_name=config.AWS_REGION)
            r = polly.synthesize_speech(
                Text=text, VoiceId=voice[0], Engine=voice[1], LanguageCode=voice[2], OutputFormat="mp3"
            )
            return r["AudioStream"].read()

        def transcribe(key):
            if config.STT_PROVIDER == "sarvam":
                return transcribe_bytes(blobs[key], key, api_key=api_key("SARVAM_API_KEY"))
            from aws_helpers import inbox_bucket

            bucket, s3 = inbox_bucket(), boto3.client("s3", region_name=config.AWS_REGION)
            s3.put_object(Bucket=bucket, Key=key, Body=blobs[key])
            return aws_transcribe(
                bucket, key, transcribe_client=boto3.client("transcribe", region_name=config.AWS_REGION),
                s3_client=s3,
            )  # fmt: skip

    deps = Deps(
        store=store,
        today=today,
        claude=claude,
        read_blob=lambda k: blobs[k],
        transcribe=transcribe,
        presign_put=lambda k, ct: f"http://localhost:{PORT}/_blob/{k}",
        write_blob=lambda k, data, ct: blobs.__setitem__(k, data),
        presign_get=lambda k: f"http://localhost:{PORT}/_blob/{k}",
        speak=speak,
    )
    deps.start_ingest = lambda state: threading.Thread(
        target=run_inline, args=(deps, state), daemon=True
    ).start()
    deps.start_morning = lambda: threading.Thread(target=run_morning, args=(deps,), daemon=True).start()
    return deps, blobs


class Handler(BaseHTTPRequestHandler):
    deps: Deps
    blobs: dict

    def _cors(self):
        self.send_header("access-control-allow-origin", "*")
        self.send_header("access-control-allow-methods", "GET,POST,PUT,OPTIONS")
        self.send_header("access-control-allow-headers", "content-type,x-pin")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def _body(self) -> bytes:
        return self.rfile.read(int(self.headers.get("content-length") or 0))

    def do_PUT(self):
        if self.path.startswith("/_blob/"):
            self.blobs[unquote(self.path[len("/_blob/") :])] = self._body()
            return self._send(200, {})
        return self._api("PUT")

    def do_GET(self):
        if self.path.startswith("/_blob/"):
            data = self.blobs.get(unquote(self.path[len("/_blob/") :]))
            if data is None:
                return self._send(404, {"error": "not found"})
            self.send_response(200)
            self._cors()
            self.send_header("content-type", "audio/mpeg")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return None
        return self._api("GET")

    def do_POST(self):
        self._api("POST")

    def _api(self, method: str):
        path = self.path.split("?")[0]
        for m, p, rx in ROUTES:
            match = rx.match(path)
            if m == method and match:
                event = {
                    "routeKey": f"{m} {p}",
                    "headers": dict(self.headers),
                    "body": self._body().decode("utf-8") if method in ("POST", "PUT") else None,
                    "pathParameters": match.groupdict() or None,
                }
                r = api.handle(self.deps, event)
                return self._send(r["statusCode"], json.loads(r["body"]))
        self._send(404, {"error": f"no route {method} {path}"})

    def _send(self, code: int, body: dict):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self._cors()
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        print(f"  {self.command} {self.path} -> {args[1] if len(args) > 1 else ''}")


def main() -> int:
    global PORT
    ap = argparse.ArgumentParser()
    ap.add_argument("--fake", action="store_true", help="no AWS: canned Claude answer and transcript")
    ap.add_argument("--real-today", action="store_true", help="use today's date instead of the demo date")
    ap.add_argument("--port", type=int, default=PORT)
    args = ap.parse_args()
    PORT = args.port
    Handler.deps, Handler.blobs = build_deps(args.fake, args.real_today)
    from seasonrush import config

    mode = "FAKE (no AWS)" if args.fake else f"real: {config.LLM_PROVIDER} + {config.STT_PROVIDER}"
    print(f"Season Rush dev API on http://localhost:{PORT}  [{mode}]  today={Handler.deps.today()}")
    print(f"Data is in memory: {len(Handler.deps.store.list_records())} demo orders. Ctrl+C to stop.")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
