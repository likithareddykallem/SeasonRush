import json
from datetime import date

import boto3
import pytest
from moto import mock_aws
from seasonrush import api
from seasonrush.pipeline import Deps, run_inline, step_fail
from seasonrush.seed import DEMO_TODAY, demo_orders
from seasonrush.store import DynamoStore, MemoryStore, order_to_dict

from tests.fakes import SNEHA, FakeClaude


def make_deps(store=None, payload=SNEHA, inline=True, blobs=None):
    store = store or MemoryStore()
    for o in demo_orders():
        store.put_record(order_to_dict(o))
    blobs = blobs if blobs is not None else {}
    deps = Deps(
        store=store,
        today=lambda: DEMO_TODAY,
        claude=lambda: FakeClaude(payload),
        read_blob=lambda k: blobs[k],
        transcribe=lambda k: {"text": "నా పేరు స్నేహ. డిజైనర్ బ్లౌజ్ ఒకటి, ఈ నెల 22 కి కావాలి", "language": "te-IN"},
        presign_put=lambda k, ct: f"https://example/{k}?ct={ct}",
    )
    started = []
    deps.start_ingest = (lambda s: run_inline(deps, s)) if inline else started.append
    deps.started = started
    return deps


def call(deps, route, body=None, oid=None, headers=None):
    ev = {"routeKey": route, "headers": headers or {}, "body": json.dumps(body) if body is not None else None}
    if oid:
        ev["pathParameters"] = {"id": oid}
    r = api.handle(deps, ev)
    return r["statusCode"], json.loads(r["body"])


def test_text_ingest_to_confirm_demo_story():
    deps = make_deps()
    code, b = call(deps, "POST /ingest", {"text": "నా పేరు స్నేహ. డిజైనర్ బ్లౌజ్ ఒకటి, ఈ నెల 22 కి కావాలి"})
    assert code == 200 and b["kind"] == "text"
    oid = b["orderId"]
    code, b = call(deps, "GET /orders/{id}", oid=oid)
    rec = b["order"]
    assert rec["stage"] == "ready" and rec["status"] == "draft"
    v = rec["verdict"]
    assert v["fits"] is False and v["suggested_date"] == "2026-12-25"
    assert "Offer 25 Dec" in v["text"]
    assert v["newly_late_names"] == ["Keerthi"]

    # what-if for the 25th
    code, b = call(deps, "POST /check", {"orderId": oid, "delivery_date": "2026-12-25"})
    assert code == 200 and b["verdict"]["fits"] is True

    # the tailor accepts the 25th
    code, b = call(deps, "POST /orders/{id}/confirm", {"delivery_date": "2026-12-25"}, oid=oid)
    assert code == 200 and b["order"]["status"] == "confirmed"
    assert b["order"]["delivery_date"] == "2026-12-25" and b["order"]["price"] == 1800
    code, b = call(deps, "GET /orders")
    assert oid in [o["orderId"] for o in b["orders"]]
    # confirming twice is refused
    code, _ = call(deps, "POST /orders/{id}/confirm", {}, oid=oid)
    assert code == 409


def test_voice_goes_through_transcribe():
    deps = make_deps()
    code, up = call(
        deps, "POST /uploads", {"filename": "PTT-20261217-WA0003.opus", "contentType": "audio/ogg"}
    )
    assert code == 200 and up["key"].startswith("inbox/") and up["key"].endswith(".ogg")
    code, b = call(deps, "POST /ingest", {"key": up["key"]})
    assert b["kind"] == "voice"
    rec = call(deps, "GET /orders/{id}", oid=b["orderId"])[1]["order"]
    assert rec["transcript"].startswith("నా పేరు") and rec["language"] == "te-IN"
    assert rec["stage"] == "ready"


def test_photo_sends_image_to_claude():
    blobs = {}
    deps = make_deps(blobs=blobs)
    fake = FakeClaude(SNEHA)
    deps.claude = lambda: fake
    up = call(deps, "POST /uploads", {"filename": "slip.jpg", "contentType": "image/jpeg"})[1]
    blobs[up["key"]] = b"\xff\xd8fakejpeg"
    call(deps, "POST /ingest", {"key": up["key"]})
    content = fake.requests[0]["messages"][0]["content"]
    assert content[0]["type"] == "image" and content[0]["source"]["media_type"] == "image/jpeg"


def test_failure_is_saved_on_the_draft():
    deps = make_deps(payload={"not": "an order"})
    deps.claude = lambda: FakeClaude(SNEHA, stop_reason="refusal")
    oid = call(deps, "POST /ingest", {"text": "hello"})[1]["orderId"]
    rec = call(deps, "GET /orders/{id}", oid=oid)[1]["order"]
    assert rec["stage"] == "failed" and "declined" in rec["error"]


def test_step_functions_error_cause_is_readable():
    deps = make_deps()
    deps.store.put_record({"orderId": "x", "status": "draft"})
    step_fail(
        deps,
        {
            "orderId": "x",
            "error": {"Error": "TranscribeError", "Cause": json.dumps({"errorMessage": "bad audio"})},
        },
    )
    assert deps.store.get_record("x")["error"] == "bad audio"


def test_missing_date_gives_no_verdict_and_confirm_needs_date():
    no_date = {**SNEHA, "delivery_date": {"value": None, "source": None}}
    deps = make_deps(payload=no_date)
    oid = call(deps, "POST /ingest", {"text": "blouse"})[1]["orderId"]
    rec = call(deps, "GET /orders/{id}", oid=oid)[1]["order"]
    assert rec["verdict"]["missing"] == ["delivery_date"]
    assert call(deps, "POST /orders/{id}/confirm", {}, oid=oid)[0] == 400
    assert call(deps, "POST /orders/{id}/confirm", {"delivery_date": "2027-01-05"}, oid=oid)[0] == 200


@pytest.mark.parametrize(
    "route,body",
    [
        ("POST /ingest", {}),
        ("POST /ingest", {"key": "inbox/a.ogg", "text": "x"}),
        ("POST /ingest", {"key": "../etc/passwd"}),
        ("POST /ingest", {"key": "inbox/a.exe"}),
        ("POST /uploads", {"filename": "noext"}),
        ("POST /uploads", {"filename": "virus.exe"}),
        ("POST /check", {"orderId": "o-101"}),
    ],
)
def test_bad_requests(route, body):
    assert call(make_deps(inline=False), route, body)[0] == 400


def test_confirm_rejects_unknown_item():
    deps = make_deps()
    oid = call(deps, "POST /ingest", {"text": "x"})[1]["orderId"]
    code, b = call(deps, "POST /orders/{id}/confirm", {"items": [{"type": "spaceship", "qty": 1}]}, oid=oid)
    assert code == 400 and "spaceship" in b["error"]


def test_pin(monkeypatch):
    monkeypatch.setenv("SHOP_PIN", "4321")
    deps = make_deps()
    assert call(deps, "GET /shop")[0] == 401
    assert call(deps, "GET /shop", headers={"X-Pin": "4321"})[0] == 200


def test_unknown_route():
    assert call(make_deps(), "DELETE /everything")[0] == 404


@mock_aws
def test_dynamo_store_round_trip():
    ddb = boto3.resource("dynamodb", region_name="ap-south-1")
    for name, keys in (("shops", ["shopId"]), ("orders", ["shopId", "orderId"])):
        ddb.create_table(
            TableName=name,
            KeySchema=[
                {"AttributeName": k, "KeyType": t} for k, t in zip(keys, ["HASH", "RANGE"], strict=False)
            ],
            AttributeDefinitions=[{"AttributeName": k, "AttributeType": "S"} for k in keys],
            BillingMode="PAY_PER_REQUEST",
        )
    store = DynamoStore(ddb.Table("shops"), ddb.Table("orders"))
    deps = make_deps(store=store)
    oid = call(deps, "POST /ingest", {"text": "Sneha blouse 22"})[1]["orderId"]
    rec = store.get_record(oid)
    assert rec["verdict"]["suggested_date"] == "2026-12-25"
    assert rec["draft"]["price"]["value"] == 1800  # Decimal -> int
    assert store.get_shop().catalog["designer_blouse"] == 5.0
    _code, b = call(
        deps, "POST /orders/{id}/confirm", {"delivery_date": "2026-12-25", "advance_paid": 500.5}, oid=oid
    )
    assert b["order"]["advance_paid"] == 500.5
    assert date.fromisoformat(b["order"]["delivery_date"]) == date(2026, 12, 25)
