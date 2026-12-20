"""Day 3: today, morning plan, pulse, notify, status, progress, shop settings."""

import json

from seasonrush import api
from seasonrush.messages import build_notify, morning_template, numbers_ok
from seasonrush.pipeline import run_morning
from seasonrush.seed import demo_orders, demo_shop

from tests.fakes import SNEHA, FakeClaude, TextClaude
from tests.test_api import call, make_deps


def daily_deps(claude=None, speak=None):
    deps = make_deps()
    blobs = {}
    deps.claude = lambda: claude
    deps.speak = speak or (lambda text, lang: None)
    deps.write_blob = lambda k, data, ct: blobs.__setitem__(k, data)
    deps.presign_get = lambda k: f"https://example/{k}"
    deps.start_morning = lambda: run_morning(deps)
    deps.blobs = blobs
    return deps


def test_today_lists_work_trials_and_money():
    code, b = call(daily_deps(), "GET /today")
    assert code == 200 and b["today"] == "2026-12-17"
    assert b["items"] and sum(i["hours"] for i in b["items"]) <= b["capacity"] + 1e-6
    assert b["hours_planned"] == b["capacity"] == 16  # busy season: the day is full
    assert [t["customer"] for t in b["trials"]] == ["Asha"] or b["trials"] == []
    assert b["money_week"]["total"] > 0
    assert b["morning"] is None


def test_morning_by_claude_with_audio():
    spoken = []
    deps = daily_deps(
        TextClaude("శుభోదయం! ఈరోజు 16 గంటల పని."), speak=lambda t, lang: spoken.append(lang) or b"MP3"
    )
    assert call(deps, "POST /morning")[0] == 200
    m = call(deps, "GET /today")[1]["morning"]
    assert m["by"] == "ai" and m["summary"].startswith("శుభోదయం") and m["lang"] == "te"
    assert m["audio_url"].startswith("https://example/audio/2026-12-17-te")
    assert spoken == ["te"] and list(deps.blobs.values()) == [b"MP3"]


def test_morning_falls_back_to_template_without_voice():
    deps = daily_deps(TextClaude(fail=True))
    call(deps, "POST /morning")
    m = call(deps, "GET /today")[1]["morning"]
    assert m["by"] == "template" and "గంటలు" in m["summary"] and "audio_url" not in m
    facts = m["facts"]
    for lang in ("te", "hi", "en"):
        assert morning_template(facts, lang)  # every language has a template


def test_morning_from_yesterday_is_hidden():
    deps = daily_deps()
    deps.store.put_meta("morning", {"date": "2026-12-16", "summary": "old"})
    assert call(deps, "GET /today")[1]["morning"] is None


def test_pulse_matches_the_demo_story():
    days = {d["day"]: d for d in call(daily_deps(), "GET /pulse")[1]["days"]}
    assert len(days) == 35
    assert days["2026-12-20"]["status"] == "closed"  # Sunday
    assert days["2026-12-22"]["promisable_hours"] < 5 <= days["2026-12-25"]["promisable_hours"]
    assert any(x["customer"] == "Priya" for x in days["2026-12-22"]["deliveries"])


def test_notify_uses_claude_text_and_builds_whatsapp_link():
    deps = daily_deps(TextClaude("నమస్తే ప్రియ గారు, మీ బ్లౌజ్ రెడీ. – Lakshmi Tailors"))
    deps.store.update_record("o-106", phone="9000000001")
    code, b = call(deps, "POST /orders/{id}/notify", {"event": "ready"}, oid="o-106")
    assert code == 200 and b["by"] == "ai"
    assert b["link"].startswith("https://wa.me/919000000001?text=")


def test_notify_template_when_claude_fails_in_customer_language():
    deps = daily_deps(TextClaude(fail=True))
    b = call(deps, "POST /orders/{id}/notify", {"event": "ready"}, oid="o-125")[1]  # Zoya, Hindi
    assert b["by"] == "template" and "तैयार" in b["text"] and "Lakshmi Tailors" in b["text"]


def test_delay_moves_the_delivery():
    deps = daily_deps()
    b = call(deps, "POST /orders/{id}/notify", {"event": "delay", "new_date": "2026-12-26"}, oid="o-106")[1]
    assert b["order"]["delivery_date"] == "2026-12-26" and "26" in b["text"]
    assert call(deps, "GET /orders/{id}", oid="o-106")[1]["order"]["delivery_date"] == "2026-12-26"


def test_notify_rules():
    deps = daily_deps()
    assert call(deps, "POST /orders/{id}/notify", {"event": "party"}, oid="o-106")[0] == 400
    oid = call(deps, "POST /ingest", {"text": "x"})[1]["orderId"]
    assert call(deps, "POST /orders/{id}/notify", {"event": "ready"}, oid=oid)[0] == 409  # still a draft


def test_status_and_progress_replan():
    deps = daily_deps()
    before = call(deps, "GET /today")[1]
    first = before["items"][0]
    code, b = call(
        deps,
        "POST /orders/{id}/progress",
        {"item_type": first["item_type"], "delta_hours": 100},
        oid=first["order_id"],
    )
    assert code == 200 and b["line_done"] is True and b["order"]["status"] == "in_progress"
    after = call(deps, "GET /today")[1]
    assert all(
        i["order_id"] != first["order_id"] or i["item_type"] != first["item_type"] for i in after["items"]
    )
    # untick
    b = call(
        deps,
        "POST /orders/{id}/progress",
        {"item_type": first["item_type"], "delta_hours": -100},
        oid=first["order_id"],
    )[1]
    assert b["line_done"] is False
    assert (
        call(deps, "POST /orders/{id}/status", {"status": "ready"}, oid="o-101")[1]["order"]["status"]
        == "ready"
    )
    assert call(deps, "POST /orders/{id}/status", {"status": "draft"}, oid="o-101")[0] == 400
    assert (
        call(deps, "POST /orders/{id}/progress", {"item_type": "sherwani", "delta_hours": 1}, oid="o-101")[0]
        == 400
    )


def test_delivered_orders_leave_the_plan():
    deps = daily_deps()
    call(deps, "POST /orders/{id}/status", {"status": "delivered"}, oid="o-106")
    assert "o-106" not in [o["orderId"] for o in call(deps, "GET /orders")[1]["orders"]]


def test_shop_settings_change_the_answer():
    deps = daily_deps(FakeClaude(SNEHA))
    oid = call(deps, "POST /ingest", {"text": "Sneha blouse 22"})[1]["orderId"]
    assert (
        call(deps, "POST /check", {"orderId": oid, "delivery_date": "2026-12-22"})[1]["verdict"]["fits"]
        is False
    )
    code, b = call(deps, "PUT /shop", {"helpers": 2, "language": "hi"})
    assert code == 200 and b["shop"]["helpers"] == 2 and b["shop"]["language"] == "hi"
    assert (
        call(deps, "POST /check", {"orderId": oid, "delivery_date": "2026-12-22"})[1]["verdict"]["fits"]
        is True
    )


def test_shop_settings_validation_and_presets():
    deps = daily_deps()
    for bad in (
        {"hours_per_day": 30},
        {"language": "fr"},
        {"catalog": {"blouse": -1}},
        {"workdays": []},
        {"preset": "x"},
    ):
        assert call(deps, "PUT /shop", bad)[0] == 400, bad
    b = call(deps, "PUT /shop", {"preset": "baker", "name": "Mary's Bakes"})[1]["shop"]
    assert "plum_cake_1kg" in b["catalog"] and b["name"] == "Mary's Bakes"
    b = call(deps, "PUT /shop", {"catalog": {"blouse": 3}})[1]["shop"]
    assert b["catalog"] == {"blouse": 3.0, "other": 3.0}


def test_notify_text_never_invents_balance():
    shop, o = demo_shop(), next(o for o in demo_orders() if o.id == "o-123")  # fully paid
    text = build_notify(None, shop, o, "ready")["text"]
    assert "₹" not in text and json.dumps(text)


def test_routes_documented():
    for r in api.ROUTES:
        assert r.split(" ", 1)[1] in api.__doc__


def test_messages_with_wrong_numbers_fall_back_to_the_template():
    deps = daily_deps(TextClaude("Good morning! 15 hours of work today."))  # the real plan is 16 h
    m = run_morning(deps)
    assert m["by"] == "template" and "15" not in m["summary"]


def test_numbers_are_compared_by_value():
    facts = {"hours": 16.0, "money": 27250, "jobs": ["a", "b"], "date": "17 Dec"}
    assert numbers_ok("17 Dec: 2 jobs, 16 hours, ₹27,250.", facts)
    assert not numbers_ok("16 hours, ₹27,500", facts)
