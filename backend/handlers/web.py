"""Serves the built web app (a Lambda layer at /opt/web) through API Gateway, which has HTTPS already.

Plan B hosting for AWS accounts that can't create CloudFront distributions yet (docs/PLAN_B.md).
"""

import base64
import gzip
import json
import mimetypes
import os
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(os.environ.get("WEB_ROOT", "/opt/web"))
TYPES = {".js": "text/javascript", ".webmanifest": "application/manifest+json", ".svg": "image/svg+xml"}


def handler(event, context):
    if event.get("rawPath") == "/config.json":
        host = event["requestContext"]["domainName"]
        return _reply(json.dumps({"apiUrl": f"https://{host}"}).encode(), "application/json", event)
    root = ROOT.resolve()
    path = (root / unquote(event.get("rawPath") or "/").lstrip("/")).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        path = root / "index.html"  # single-page app: unknown paths load the app
    ctype = TYPES.get(path.suffix) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return _reply(path.read_bytes(), ctype, event)


def _reply(body: bytes, ctype: str, event: dict) -> dict:
    headers = {"content-type": ctype, "cache-control": "no-cache"}
    if not ctype.startswith("image/png"):
        headers["content-type"] = f"{ctype}; charset=utf-8"
        if "gzip" in (event.get("headers") or {}).get("accept-encoding", ""):
            body, headers["content-encoding"] = gzip.compress(body), "gzip"
    return {
        "statusCode": 200,
        "headers": headers,
        "body": base64.b64encode(body).decode(),
        "isBase64Encoded": True,
    }
