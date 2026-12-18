"""Persistence: Shop and Order <-> DynamoDB items, plus an in-memory store for local runs and tests.

One table row per order (Orders: shopId / orderId). Drafts live in the same table with
status "draft" and extra fields: stage, draft (Claude's sourced JSON), verdict, error.
Tasks are never stored: the plan is recomputed from open orders on every request.
"""

import time
import uuid
from datetime import date
from decimal import Decimal
from typing import Any, Protocol

from seasonrush.models import Item, Order, Shop

SHOP_ID = "demo"  # single shop for the hackathon (PLAN.md: shared PIN, no Cognito)


# ------------------------------------------------------------------------------------- conversions
def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def _date(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


def to_ddb(v: Any) -> Any:
    """DynamoDB wants Decimal, not float; drop None inside dicts."""
    if isinstance(v, float):
        return Decimal(str(v))
    if isinstance(v, dict):
        return {k: to_ddb(x) for k, x in v.items() if x is not None}
    if isinstance(v, list | tuple):
        return [to_ddb(x) for x in v]
    return v


def from_ddb(v: Any) -> Any:
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    if isinstance(v, dict):
        return {k: from_ddb(x) for k, x in v.items()}
    if isinstance(v, list):
        return [from_ddb(x) for x in v]
    return v


def shop_to_dict(s: Shop) -> dict:
    return {
        "name": s.name,
        "language": s.language,
        "hours_per_day": s.hours_per_day,
        "helpers": s.helpers,
        "helper_hours": s.helper_hours,
        "workdays": sorted(s.workdays),
        "holidays": sorted(d.isoformat() for d in s.holidays),
        "buffer_days": s.buffer_days,
        "catalog": dict(s.catalog),
    }


def shop_from_dict(d: dict) -> Shop:
    return Shop(
        name=d["name"],
        language=d.get("language", "te"),
        hours_per_day=float(d.get("hours_per_day", 9)),
        helpers=int(d.get("helpers", 0)),
        helper_hours=float(d.get("helper_hours", 7)),
        workdays=frozenset(int(x) for x in d.get("workdays", [0, 1, 2, 3, 4, 5])),
        holidays=frozenset(date.fromisoformat(x) for x in d.get("holidays", [])),
        buffer_days=int(d.get("buffer_days", 1)),
        catalog={k: float(v) for k, v in (d.get("catalog") or {}).items()},
    )


def order_to_dict(o: Order) -> dict:
    return {
        "orderId": o.id,
        "customer": o.customer,
        "items": [
            {"type": i.type, "qty": i.qty, "notes": i.notes, "hours_done": i.hours_done} for i in o.items
        ],
        "delivery_date": _iso(o.delivery_date),
        "status": o.status,
        "trial_date": _iso(o.trial_date),
        "phone": o.phone,
        "language": o.language,
        "price": o.price,
        "advance_paid": o.advance_paid,
        "created_seq": o.created_seq,
    }


def order_from_dict(d: dict) -> Order:
    return Order(
        id=d["orderId"],
        customer=d.get("customer") or "Customer",
        items=[
            Item(i["type"], int(i.get("qty", 1)), i.get("notes", ""), float(i.get("hours_done", 0)))
            for i in d.get("items", [])
        ],
        delivery_date=date.fromisoformat(d["delivery_date"]),
        status=d.get("status", "confirmed"),
        trial_date=_date(d.get("trial_date")),
        phone=d.get("phone", ""),
        language=d.get("language", "te"),
        price=d.get("price"),
        advance_paid=d.get("advance_paid"),
        created_seq=int(d.get("created_seq", 0)),
    )


def new_order_id() -> str:
    # Sortable by time, short enough to read out loud.
    return f"o-{time.strftime('%m%d%H%M%S')}-{uuid.uuid4().hex[:4]}"


# ------------------------------------------------------------------------------------------ stores
class Store(Protocol):
    def get_shop(self) -> Shop | None: ...
    def put_shop(self, shop: Shop) -> None: ...
    def get_record(self, order_id: str) -> dict | None: ...
    def put_record(self, rec: dict) -> None: ...
    def update_record(self, order_id: str, **fields: Any) -> None: ...
    def list_records(self) -> list[dict]: ...
    def get_meta(self, key: str) -> dict | None: ...
    def put_meta(self, key: str, value: dict) -> None: ...


def orders_of(records: list[dict]) -> list[Order]:
    """Records that are real orders (not drafts or failed ingests) for the capacity engine."""
    return [order_from_dict(r) for r in records if r.get("status") != "draft" and r.get("delivery_date")]


class MemoryStore:
    def __init__(self) -> None:
        self.shop: Shop | None = None
        self.records: dict[str, dict] = {}
        self.meta: dict[str, dict] = {}

    def get_meta(self, key: str) -> dict | None:
        v = self.meta.get(key)
        return from_ddb(to_ddb(v)) if v else None

    def put_meta(self, key: str, value: dict) -> None:
        self.meta[key] = from_ddb(to_ddb(value))

    def get_shop(self) -> Shop | None:
        return self.shop

    def put_shop(self, shop: Shop) -> None:
        self.shop = shop

    def get_record(self, order_id: str) -> dict | None:
        r = self.records.get(order_id)
        return from_ddb(to_ddb(r)) if r else None  # copy, same round-trip as DynamoDB

    def put_record(self, rec: dict) -> None:
        self.records[rec["orderId"]] = from_ddb(to_ddb(rec))

    def update_record(self, order_id: str, **fields: Any) -> None:
        rec = self.records.setdefault(order_id, {"orderId": order_id})
        rec.update(from_ddb(to_ddb(fields)))

    def list_records(self) -> list[dict]:
        return [from_ddb(to_ddb(r)) for r in self.records.values()]


class DynamoStore:
    def __init__(self, shops_table: Any, orders_table: Any, shop_id: str = SHOP_ID) -> None:
        self.shops, self.orders, self.shop_id = shops_table, orders_table, shop_id

    def get_meta(self, key: str) -> dict | None:
        """Small per-shop documents (e.g. today's morning plan) in the Shops table."""
        item = self.shops.get_item(Key={"shopId": f"{self.shop_id}#{key}"}).get("Item")
        return from_ddb(item.get("value")) if item else None

    def put_meta(self, key: str, value: dict) -> None:
        self.shops.put_item(Item=to_ddb({"shopId": f"{self.shop_id}#{key}", "value": value}))

    def get_shop(self) -> Shop | None:
        item = self.shops.get_item(Key={"shopId": self.shop_id}).get("Item")
        return shop_from_dict(from_ddb(item)) if item else None

    def put_shop(self, shop: Shop) -> None:
        self.shops.put_item(Item=to_ddb({"shopId": self.shop_id, **shop_to_dict(shop)}))

    def get_record(self, order_id: str) -> dict | None:
        item = self.orders.get_item(Key={"shopId": self.shop_id, "orderId": order_id}).get("Item")
        return from_ddb(item) if item else None

    def put_record(self, rec: dict) -> None:
        self.orders.put_item(Item=to_ddb({"shopId": self.shop_id, **rec}))

    def update_record(self, order_id: str, **fields: Any) -> None:
        names = {f"#{k}": k for k in fields}
        values = {f":{k}": to_ddb(v) for k, v in fields.items()}
        self.orders.update_item(
            Key={"shopId": self.shop_id, "orderId": order_id},
            UpdateExpression="SET " + ", ".join(f"#{k} = :{k}" for k in fields),
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
        )

    def list_records(self) -> list[dict]:
        from boto3.dynamodb.conditions import Key

        out, kwargs = [], {"KeyConditionExpression": Key("shopId").eq(self.shop_id)}
        while True:
            page = self.orders.query(**kwargs)
            out += [from_ddb(i) for i in page.get("Items", [])]
            if "LastEvaluatedKey" not in page:
                return out
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
