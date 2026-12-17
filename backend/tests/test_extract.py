import copy
import json
from datetime import date
from pathlib import Path

import anthropic
import httpx2
import pytest
from seasonrush.capacity import check_new_order
from seasonrush.extract import ExtractionError, extract_order, grounded, order_schema, post_check, to_order
from seasonrush.seed import DEMO_TODAY, demo_orders, demo_shop

from tests.fakes import SNEHA, FakeClaude

ROOT = Path(__file__).resolve().parents[2]
TEXT = (ROOT / "eval/samples/te_sneha_blouse.txt").read_text(encoding="utf-8")


def run(payload, text=TEXT, kind="text"):
    return extract_order(FakeClaude(payload), shop=demo_shop(), today=DEMO_TODAY, text=text, kind=kind)


def test_clean_extraction_has_no_flags():
    d = run(copy.deepcopy(SNEHA))
    assert d["uncertain_fields"] == [] and d["checks"] == []


def test_invented_value_is_flagged_by_grounding():
    p = copy.deepcopy(SNEHA)
    p["measurements"].append({"item_index": 0, "name": "hip", "value": 38, "unit": "in", "source": "hip 38"})
    d = run(p)
    assert "measurements[2]" in d["uncertain_fields"]
    assert any("not found" in c["problem"] for c in d["checks"])


def test_grounding_ignores_case_spacing_and_punctuation():
    assert grounded("Chest 40,", "…chest   40, waist 34")
    assert grounded("ఈ నెల 22 కి", TEXT)
    assert not grounded("hip 38", TEXT)
    assert not grounded("", TEXT)


@pytest.mark.parametrize(
    "mutate,field",
    [
        (lambda p: p["delivery_date"].update(value="2026-12-01"), "delivery_date"),  # past
        (lambda p: p["delivery_date"].update(value="22-12-2026"), "delivery_date"),  # bad format
        (lambda p: p["measurements"][0].update(value=340), "measurements[0]"),  # bust 340 in
        (lambda p: p["advance_paid"].update(value=5000, source="1800"), "advance_paid"),
        (lambda p: p["customer"]["phone"].update(value="12345", source="9876543210"), "customer.phone"),
        (lambda p: p.update(items=[]), "items"),
    ],
)
def test_post_checks(mutate, field):
    p = copy.deepcopy(SNEHA)
    mutate(p)
    assert field in post_check(p, source_text=TEXT, today=DEMO_TODAY)["uncertain_fields"]


def test_photo_inputs_skip_string_grounding():
    p = copy.deepcopy(SNEHA)
    p["price"]["source"] = "photo: slip, bottom line"
    d = extract_order(
        FakeClaude(p), shop=demo_shop(), today=DEMO_TODAY, images=[(b"img", "image/jpeg")], kind="photo"
    )
    assert "price" not in d["uncertain_fields"]


def test_cm_measurements_are_checked_in_inches():
    p = copy.deepcopy(SNEHA)
    p["measurements"][0].update(value=86, unit="cm")  # 34 in
    assert "measurements[0]" not in post_check(p, source_text=None, today=DEMO_TODAY)["uncertain_fields"]


def test_request_uses_structured_output_and_sends_image():
    fake = FakeClaude(copy.deepcopy(SNEHA))
    extract_order(fake, shop=demo_shop(), today=DEMO_TODAY, text="hello", images=[(b"\x89PNG", "image/png")])
    req = fake.requests[0]
    assert req["output_config"]["format"]["type"] == "json_schema"
    assert "temperature" not in req
    content = req["messages"][0]["content"]
    assert content[0]["type"] == "image" and content[-1]["type"] == "text"
    assert "2026-12-17 (Thursday)" in content[-1]["text"]


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_bad_stop_reasons_raise(stop):
    with pytest.raises(ExtractionError):
        extract_order(FakeClaude(SNEHA, stop_reason=stop), shop=demo_shop(), today=DEMO_TODAY, text="x")


def test_empty_input_raises():
    with pytest.raises(ExtractionError):
        extract_order(FakeClaude(SNEHA), shop=demo_shop(), today=DEMO_TODAY)


def test_schema_is_strict_everywhere():
    def walk(s):
        if s.get("type") == "object":
            assert s["additionalProperties"] is False and sorted(s["required"]) == sorted(s["properties"])
            for v in s["properties"].values():
                walk(v)
        for key in ("items",):
            if isinstance(s.get(key), dict):
                walk(s[key])
        for alt in s.get("anyOf", []):
            walk(alt)

    walk(order_schema(list(demo_shop().catalog)))


def test_draft_to_order_then_capacity_check():
    d = run(copy.deepcopy(SNEHA))
    conv = to_order(d)
    assert conv.order and conv.order.delivery_date == date(2026, 12, 22)
    v = check_new_order(demo_shop(), demo_orders(), conv.order, DEMO_TODAY)
    assert not v.fits and v.suggested_date == date(2026, 12, 25)
    p = copy.deepcopy(SNEHA)
    p["delivery_date"] = {"value": None, "source": None}
    assert to_order(post_check(p, source_text=TEXT, today=DEMO_TODAY)).missing == ["delivery_date"]


def test_real_sdk_request_and_parsing_over_fake_http():
    seen = {}

    def handle(request: httpx2.Request) -> httpx2.Response:
        seen["url"], seen["body"] = str(request.url), json.loads(request.content)
        return httpx2.Response(
            200,
            json={
                "id": "m",
                "type": "message",
                "role": "assistant",
                "model": "anthropic.claude-opus-5-5",
                "content": [{"type": "text", "text": json.dumps(SNEHA, ensure_ascii=False)}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        )

    client = anthropic.AnthropicBedrockMantle(
        aws_region="us-east-1",
        aws_access_key="x",
        aws_secret_key="y",
        max_retries=0,
        http_client=httpx2.Client(transport=httpx2.MockTransport(handle)),
    )
    d = extract_order(client, shop=demo_shop(), today=DEMO_TODAY, text=TEXT)
    assert "bedrock-mantle.us-east-1" in seen["url"]
    assert seen["body"]["model"] == "anthropic.claude-opus-5-5"
    assert seen["body"]["output_config"]["format"]["type"] == "json_schema"
    assert d["customer"]["name"]["value"] == "Sneha"
