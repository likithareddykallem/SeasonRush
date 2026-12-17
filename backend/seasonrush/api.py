"""HTTP API routes (PLAN.md §6). API Gateway HTTP API (payload v2) -> handlers/api.py -> handle().

Day 2 routes:
    GET  /shop                    shop profile (seeded with the demo shop on first call)
    POST /uploads                 {filename, contentType} -> {key, url}  (presigned S3 PUT)
    POST /ingest                  {key} or {text} -> {orderId}  (starts IngestWorkflow)
    GET  /orders                  open orders by delivery date
    GET  /orders/{id}             draft or order, with stage, sources and capacity verdict
    POST /orders/{id}/confirm     save with the tailor's edits -> status confirmed
    POST /check                   {orderId, delivery_date} -> verdict for another date
"""

import base64
import hmac
import json
import os
import re
from datetime import date
from typing import Any

from seasonrush.extract import to_order
from seasonrush.models import Item, Order
from seasonrush.pipeline import Deps, ensure_shop, kind_of, verdict_for
from seasonrush.store import new_order_id, order_from_dict, order_to_dict, orders_of, shop_to_dict
from seasonrush.transcribe import upload_key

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


ROUTES = {
    "GET /shop": get_shop,
    "POST /uploads": post_upload,
    "POST /ingest": post_ingest,
    "GET /orders": list_orders,
    "GET /orders/{id}": get_order,
    "POST /orders/{id}/confirm": confirm_order,
    "POST /check": post_check,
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
