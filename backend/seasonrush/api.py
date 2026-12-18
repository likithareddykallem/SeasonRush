"""HTTP API routes (PLAN.md §6). API Gateway HTTP API (payload v2) -> handlers/api.py -> handle().

Day 2 routes:
    GET  /shop                    shop profile (seeded with the demo shop on first call)
    POST /uploads                 {filename, contentType} -> {key, url}  (presigned S3 PUT)
    POST /ingest                  {key} or {text} -> {orderId}  (starts IngestWorkflow)
    GET  /orders                  open orders by delivery date
    GET  /orders/{id}             draft or order, with stage, sources and capacity verdict
    POST /orders/{id}/confirm     save with the tailor's edits -> status confirmed
    POST /check                   {orderId, delivery_date} -> verdict for another date

Day 3 routes:
    PUT  /shop                    settings: hours, helpers, buffer, language, item hours, preset
    GET  /today                   today's stitching list, trials, deliveries, money + morning plan
    POST /morning                 (re)build the morning plan now (async; poll GET /today)
    GET  /pulse                   Season Pulse: promisable hours per delivery date, next 30 days
    POST /orders/{id}/notify      {event: trial|ready|delay, new_date?} -> message + wa.me link
    POST /orders/{id}/status      {status} -> in_progress | trial | ready | delivered | cancelled
    POST /orders/{id}/progress    {item_type, delta_hours} -> tick work done (re-plans)
"""

import base64
import hmac
import json
import os
import re
from datetime import date, timedelta
from typing import Any

from seasonrush.capacity import plan
from seasonrush.catalog import PRESETS
from seasonrush.extract import to_order
from seasonrush.messages import NOTIFY_EVENTS, build_notify
from seasonrush.models import STATUSES, Item, Order
from seasonrush.pipeline import Deps, ensure_shop, kind_of, verdict_for
from seasonrush.store import (
    new_order_id,
    order_from_dict,
    order_to_dict,
    orders_of,
    shop_from_dict,
    shop_to_dict,
)
from seasonrush.transcribe import upload_key
from seasonrush.views import money_to_collect, season_pulse, today_list, whatsapp_link

MAX_TEXT = 4000


class HttpError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status, self.message = status, message


def _json(status: int, body: Any) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json; charset=utf-8"},
        "body": json.dumps(body, ensure_ascii=False, default=str),
    }


def _body(event: dict) -> dict:
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise HttpError(400, "body must be JSON") from e
    if not isinstance(data, dict):
        raise HttpError(400, "body must be a JSON object")
    return data


def _check_pin(event: dict) -> None:
    pin = os.environ.get("SHOP_PIN", "")
    if not pin:
        return
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    if not hmac.compare_digest(headers.get("x-pin", ""), pin):
        raise HttpError(401, "wrong PIN")


# ----------------------------------------------------------------------------------------- routes
def get_shop(deps: Deps, event: dict) -> dict:
    return {"shop": shop_to_dict(ensure_shop(deps.store)), "today": deps.today().isoformat()}


def post_upload(deps: Deps, event: dict) -> dict:
    b = _body(event)
    filename = str(b.get("filename") or "")
    ctype = str(b.get("contentType") or "application/octet-stream")
    if "." not in filename:
        raise HttpError(400, "filename needs an extension, e.g. note.opus or slip.jpg")
    key = upload_key(filename)
    try:
        kind_of(key)
    except ValueError as e:
        raise HttpError(400, str(e)) from e
    return {"key": key, "url": deps.presign_put(key, ctype), "contentType": ctype}


def post_ingest(deps: Deps, event: dict) -> dict:
    b = _body(event)
    key, text = b.get("key"), b.get("text")
    if bool(key) == bool(text):
        raise HttpError(400, "send exactly one of key or text")
    if key and (not isinstance(key, str) or not re.fullmatch(r"inbox/[\w.-]+", key)):
        raise HttpError(400, "key must come from POST /uploads")
    if text and (not isinstance(text, str) or len(text) > MAX_TEXT):
        raise HttpError(400, f"text must be a string up to {MAX_TEXT} characters")
    try:
        kind = kind_of(key) if key else "text"
    except ValueError as e:
        raise HttpError(400, str(e)) from e
    oid = new_order_id()
    deps.store.put_record(
        {
            "orderId": oid,
            "status": "draft",
            "stage": "queued",
            "kind": kind,
            "input_key": key,
            "input_text": text,
        }
    )
    state = {"orderId": oid, "kind": kind, "key": key, "text": text}
    deps.start_ingest(state)
    return {"orderId": oid, "kind": kind}


def list_orders(deps: Deps, event: dict) -> dict:
    orders = sorted(
        (o for o in orders_of(deps.store.list_records()) if o.status not in {"delivered", "cancelled"}),
        key=lambda o: (o.delivery_date, o.created_seq),
    )
    return {"orders": [order_to_dict(o) for o in orders], "today": deps.today().isoformat()}


def _record(deps: Deps, oid: str) -> dict:
    rec = deps.store.get_record(oid)
    if not rec:
        raise HttpError(404, f"no order {oid}")
    return rec


def get_order(deps: Deps, event: dict, oid: str) -> dict:
    return {"order": _record(deps, oid), "today": deps.today().isoformat()}


def _num(v: Any, field: str) -> float | None:
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError) as e:
        raise HttpError(400, f"{field} must be a number") from e


def _day(v: Any, field: str) -> date | None:
    if not v:
        return None
    try:
        return date.fromisoformat(str(v))
    except ValueError as e:
        raise HttpError(400, f"{field} must be YYYY-MM-DD") from e


def confirm_order(deps: Deps, event: dict, oid: str) -> dict:
    """Edits override the draft. Status becomes confirmed even if the verdict said no:
    the tailor decides (they may have agreed a later date by phone)."""
    rec = _record(deps, oid)
    if rec.get("status") != "draft":
        raise HttpError(409, f"order {oid} is already {rec.get('status')}")
    edits = _body(event)
    draft = rec.get("draft") or {}
    if edits.get("delivery_date"):  # the tailor may fill in a date Claude couldn't find
        draft = {**draft, "delivery_date": {"value": str(edits["delivery_date"]), "source": None}}
    base = to_order(draft, oid).order
    shop = ensure_shop(deps.store)
    items_in = edits.get("items")
    if items_in is not None:
        items = []
        for i in items_in:
            t = str(i.get("type", ""))
            if t not in shop.catalog:
                raise HttpError(400, f"unknown item type {t!r}")
            items.append(Item(t, max(int(i.get("qty") or 1), 1), str(i.get("notes") or "")))
    else:
        items = base.items if base else []
    delivery = _day(edits.get("delivery_date"), "delivery_date") or (base.delivery_date if base else None)
    if not items or not delivery:
        raise HttpError(400, "an order needs at least one item and a delivery date")
    existing = orders_of(deps.store.list_records())
    order = Order(
        id=oid,
        customer=str(edits.get("customer") or (base.customer if base else "") or "Customer"),
        items=items,
        delivery_date=delivery,
        status="confirmed",
        trial_date=_day(edits.get("trial_date"), "trial_date")
        if "trial_date" in edits
        else (base.trial_date if base else None),
        phone=str(edits.get("phone") if "phone" in edits else (base.phone if base else "")) or "",
        language=str(edits.get("language") or (base.language if base else shop.language)),
        price=_num(edits["price"], "price") if "price" in edits else (base.price if base else None),
        advance_paid=_num(edits["advance_paid"], "advance_paid")
        if "advance_paid" in edits
        else (base.advance_paid if base else None),
        created_seq=max([o.created_seq for o in existing] + [0]) + 1,
    )
    deps.store.update_record(oid, **{k: v for k, v in order_to_dict(order).items() if k != "orderId"})
    measurements = (rec.get("draft") or {}).get("measurements") or []
    if measurements:
        deps.store.update_record(oid, measurements=measurements)
    return {"order": order_to_dict(order_from_dict(_record(deps, oid)))}


def post_check(deps: Deps, event: dict) -> dict:
    b = _body(event)
    oid = str(b.get("orderId") or "")
    day = _day(b.get("delivery_date"), "delivery_date")
    if not oid or not day:
        raise HttpError(400, "send orderId and delivery_date")
    rec = _record(deps, oid)
    return {"verdict": verdict_for(deps, rec.get("draft") or {}, oid, day.isoformat())}


# ------------------------------------------------------------------------------ Day 3: daily use
def _order(deps: Deps, oid: str) -> Order:
    rec = _record(deps, oid)
    if rec.get("status") == "draft" or not rec.get("delivery_date"):
        raise HttpError(409, f"order {oid} is not confirmed yet")
    return order_from_dict(rec)


def _save(deps: Deps, o: Order) -> dict:
    deps.store.update_record(o.id, **{k: v for k, v in order_to_dict(o).items() if k != "orderId"})
    return order_to_dict(o)


def put_shop(deps: Deps, event: dict) -> dict:
    b = _body(event)
    cur = shop_to_dict(ensure_shop(deps.store))
    if b.get("preset"):
        if b["preset"] not in PRESETS:
            raise HttpError(400, f"preset must be one of {', '.join(PRESETS)}")
        cur["catalog"] = dict(PRESETS[b["preset"]])
    limits = {"hours_per_day": (0, 16), "helpers": (0, 20), "helper_hours": (0, 16), "buffer_days": (0, 7)}
    for k, (lo, hi) in limits.items():
        if k in b:
            v = _num(b[k], k)
            if v is None or not lo <= v <= hi:
                raise HttpError(400, f"{k} must be between {lo} and {hi}")
            cur[k] = v
    if "name" in b:
        cur["name"] = str(b["name"]).strip()[:60] or cur["name"]
    if "language" in b:
        if b["language"] not in ("te", "hi", "en"):
            raise HttpError(400, "language must be te, hi or en")
        cur["language"] = b["language"]
    if "workdays" in b:
        days = sorted({int(x) for x in b["workdays"] if 0 <= int(x) <= 6})
        if not days:
            raise HttpError(400, "at least one workday")
        cur["workdays"] = days
    if "catalog" in b and not b.get("preset"):
        cat = {}
        for k, v in dict(b["catalog"]).items():
            h = _num(v, f"hours for {k}")
            if not re.fullmatch(r"[a-z0-9_]{1,40}", str(k)) or h is None or not 0 < h <= 200:
                raise HttpError(400, f"bad item {k!r}: hours must be between 0 and 200")
            cat[str(k)] = h
        if not cat:
            raise HttpError(400, "the item list cannot be empty")
        cat.setdefault("other", 3.0)
        cur["catalog"] = cat
    shop = shop_from_dict(cur)
    deps.store.put_shop(shop)
    return {"shop": shop_to_dict(shop)}


def get_today(deps: Deps, event: dict) -> dict:
    shop, today = ensure_shop(deps.store), deps.today()
    orders = orders_of(deps.store.list_records())
    by_id = {o.id: o for o in orders}
    p = plan(shop, orders, today)
    t = today_list(shop, orders, today, p)

    def brief(oid: str) -> dict:
        o = by_id[oid]
        return {**order_to_dict(o), "balance_due": o.balance_due}

    morning = deps.store.get_meta("morning")
    if morning and morning.get("date") != today.isoformat():
        morning = None  # yesterday's plan: don't show it
    if morning and morning.get("audio_key"):
        morning["audio_url"] = deps.presign_get(morning["audio_key"])
    week = money_to_collect(orders, today, today + timedelta(days=6))
    return {
        "today": today.isoformat(),
        "capacity": t["capacity"],
        "hours_planned": t["hours_planned"],
        "items": [
            {
                "order_id": i.order_id,
                "customer": i.customer,
                "item_type": i.item_type,
                "piece": i.piece,
                "hours": i.hours,
                "delivery_date": i.delivery.isoformat(),
                "finishes_today": i.finishes_today,
            }
            for i in t["items"]
        ],
        "trials": [brief(i) for i in t["trials"]],
        "deliveries": [brief(i) for i in t["deliveries"]],
        "at_risk": [{"order_id": i, "customer": by_id[i].customer} for i in t["at_risk"] if i in by_id],
        "money_week": {
            "total": week["total"],
            "orders": [
                {"order_id": oid, "customer": c, "delivery_date": d.isoformat(), "balance_due": bal}
                for oid, c, d, bal in week["orders"]
            ],
        },
        "morning": morning,
    }


def post_morning(deps: Deps, event: dict) -> dict:
    deps.start_morning()
    return {"started": True}


def get_pulse(deps: Deps, event: dict) -> dict:
    shop, today = ensure_shop(deps.store), deps.today()
    orders = orders_of(deps.store.list_records())
    names = {o.id: o.customer for o in orders}
    return {
        "today": today.isoformat(),
        "days": [
            {
                "day": d.day.isoformat(),
                "capacity": d.capacity,
                "promisable_hours": d.promisable_hours,
                "status": d.status,
                "deliveries": [{"order_id": i, "customer": names.get(i, i)} for i in d.deliveries],
                "late_risk": d.late_risk,
            }
            for d in season_pulse(shop, orders, today, days=35)
        ],
    }


def notify(deps: Deps, event: dict, oid: str) -> dict:
    b = _body(event)
    ev = b.get("event")
    if ev not in NOTIFY_EVENTS:
        raise HttpError(400, f"event must be one of {', '.join(NOTIFY_EVENTS)}")
    o = _order(deps, oid)
    new_date = _day(b.get("new_date"), "new_date")
    if ev == "delay" and new_date:
        o.delivery_date = new_date  # the tailor moved the delivery: re-plan from now on
        _save(deps, o)
    try:
        client = deps.claude()
    except Exception:  # noqa: BLE001
        client = None
    msg = build_notify(client, ensure_shop(deps.store), o, ev, new_date)
    return {**msg, "link": whatsapp_link(o.phone, msg["text"]), "order": order_to_dict(o)}


def set_status(deps: Deps, event: dict, oid: str) -> dict:
    status = _body(event).get("status")
    if status not in STATUSES or status == "draft":
        raise HttpError(400, f"status must be one of {', '.join(s for s in STATUSES if s != 'draft')}")
    o = _order(deps, oid)
    o.status = status
    return {"order": _save(deps, o)}


def progress(deps: Deps, event: dict, oid: str) -> dict:
    """Tick (or untick) work on one item line: hours_done moves by delta_hours, kept within limits."""
    b = _body(event)
    o = _order(deps, oid)
    delta = _num(b.get("delta_hours"), "delta_hours")
    if delta is None:
        raise HttpError(400, "send delta_hours")
    shop = ensure_shop(deps.store)
    line = next((i for i in o.items if i.type == b.get("item_type")), None)
    if line is None:
        raise HttpError(400, f"order {oid} has no {b.get('item_type')!r}")
    full = shop.hours_for(line.type) * line.qty
    line.hours_done = round(min(max(line.hours_done + delta, 0.0), full), 2)
    if o.status == "confirmed" and line.hours_done > 0:
        o.status = "in_progress"
    return {"order": _save(deps, o), "line_done": line.hours_done >= full}


ROUTES = {
    "GET /shop": get_shop,
    "POST /uploads": post_upload,
    "POST /ingest": post_ingest,
    "GET /orders": list_orders,
    "GET /orders/{id}": get_order,
    "POST /orders/{id}/confirm": confirm_order,
    "POST /check": post_check,
    "PUT /shop": put_shop,
    "GET /today": get_today,
    "POST /morning": post_morning,
    "GET /pulse": get_pulse,
    "POST /orders/{id}/notify": notify,
    "POST /orders/{id}/status": set_status,
    "POST /orders/{id}/progress": progress,
}


def handle(deps: Deps, event: dict) -> dict:
    route = event.get("routeKey", "")
    fn = ROUTES.get(route)
    try:
        if fn is None:
            raise HttpError(404, f"no route {route}")
        _check_pin(event)
        params = event.get("pathParameters") or {}
        result = fn(deps, event, params["id"]) if "{id}" in route else fn(deps, event)
        return _json(200, result)
    except HttpError as e:
        return _json(e.status, {"error": e.message})
