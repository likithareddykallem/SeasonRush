import base64
import gzip
import json

import pytest
from handlers import web


@pytest.fixture
def site(tmp_path, monkeypatch):
    root = tmp_path / "web"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text("<div id=root>", encoding="utf-8")
    (root / "assets" / "a.js").write_text("let x", encoding="utf-8")
    (root / "icon.png").write_bytes(b"\x89PNG")
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    monkeypatch.setattr(web, "ROOT", root)


def get(path, **headers):
    r = web.handler(
        {"rawPath": path, "headers": headers, "requestContext": {"domainName": "x.example.com"}}, None
    )
    return r["headers"], base64.b64decode(r["body"])


def test_files_have_the_right_type(site):
    assert get("/assets/a.js") == (
        {"content-type": "text/javascript; charset=utf-8", "cache-control": "no-cache"},
        b"let x",
    )
    assert get("/icon.png")[0]["content-type"] == "image/png"


def test_unknown_and_outside_paths_load_the_app(site):
    for path in ("/", "/some/deep/link", "/../secret.txt", "/%2e%2e/secret.txt"):
        assert get(path)[1] == b"<div id=root>", path


def test_config_points_at_the_same_host(site):
    assert json.loads(get("/config.json")[1]) == {"apiUrl": "https://x.example.com"}


def test_gzip(site):
    headers, body = get("/", **{"accept-encoding": "gzip, br"})
    assert headers["content-encoding"] == "gzip" and gzip.decompress(body) == b"<div id=root>"
