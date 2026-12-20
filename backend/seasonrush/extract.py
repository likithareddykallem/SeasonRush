"""Messy message -> structured draft order (PLAN.md §4).

One model call (Claude on Bedrock by default) with structured output (`output_config.format` + JSON schema), then
deterministic post-checks in code:
- every value must be *grounded*: its source quote must appear in the message (text/voice inputs),
- dates must be real and in the future, measurements plausible, advance <= price.
Anything that fails a check is added to `uncertain_fields` so the tailor confirms it.
Nothing is ever saved without the tailor tapping Confirm (that happens in the app).
"""

import base64
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import anthropic

from seasonrush import config
from seasonrush.gemini import GeminiClient
from seasonrush.keys import api_key
from seasonrush.models import Item, Order, Shop

SYSTEM_PROMPT = (Path(__file__).parent / "extract_prompt.md").read_text(encoding="utf-8")
LANGS = ["te", "hi", "en", "other"]


class ExtractionError(RuntimeError):
    pass


def make_client() -> anthropic.Anthropic | anthropic.AnthropicBedrockMantle | GeminiClient:
    if config.LLM_PROVIDER == "gemini":
        return GeminiClient(api_key("GEMINI_API_KEY"))
    if config.LLM_PROVIDER == "anthropic":
        return anthropic.Anthropic(
            api_key=api_key("ANTHROPIC_API_KEY"), timeout=config.CLAUDE_TIMEOUT_S, max_retries=2
        )
    return anthropic.AnthropicBedrockMantle(
        aws_region=config.BEDROCK_REGION, timeout=config.CLAUDE_TIMEOUT_S, max_retries=2
    )


# ------------------------------------------------------------------------------------ schema
def _nullable(t: str, description: str = "") -> dict:
    s: dict = {"anyOf": [{"type": t}, {"type": "null"}]}
    if description:
        s["description"] = description
    return s


def _sourced(t: str, description: str = "") -> dict:
    return {
        "type": "object",
        "properties": {
            "value": _nullable(t, description),
            "source": _nullable("string", "exact words from the message, or 'photo: ...'"),
        },
        "required": ["value", "source"],
        "additionalProperties": False,
    }


def _obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def order_schema(item_types: list[str]) -> dict:
    return _obj(
        {
            "customer": _obj(
                {
                    "name": _sourced("string"),
                    "phone": _sourced("string"),
                    "language": {"type": "string", "enum": LANGS},
                }
            ),
            "items": {
                "type": "array",
                "items": _obj(
                    {
                        "type": {"type": "string", "enum": sorted(set(item_types) | {"other"})},
                        "qty": {"type": "integer"},
                        "notes": {"type": "string", "description": "design details, fabric, style"},
                        "source": {"type": "string"},
                    }
                ),
            },
            "measurements": {
                "type": "array",
                "items": _obj(
                    {
                        "item_index": {"type": "integer"},
                        "name": {
                            "type": "string",
                            "description": "e.g. bust, waist, length, shoulder, sleeve",
                        },
                        "value": {"type": "number"},
                        "unit": {"type": "string", "enum": ["in", "cm"]},
                        "source": {"type": "string"},
                    }
                ),
            },
            "delivery_date": _sourced("string", "YYYY-MM-DD"),
            "trial_date": _sourced("string", "YYYY-MM-DD"),
            "price": _sourced("number", "agreed total in rupees"),
            "advance_paid": _sourced("number", "rupees already paid"),
            "uncertain_fields": {"type": "array", "items": {"type": "string"}},
            "questions_for_tailor": {"type": "array", "items": {"type": "string"}},
        }
    )


# ------------------------------------------------------------------------------------ call Claude
def _user_content(
    *,
    text: str | None,
    images: list[tuple[bytes, str]],
    kind: str,
    detected_language: str | None,
    today: date,
    shop: Shop,
    known_customers: list[str],
) -> list[dict]:
    blocks: list[dict] = []
    for data, media_type in images:
        blocks.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": media_type,
                    "data": base64.b64encode(data).decode(),
                },
            }
        )
    context = {
        "today": f"{today.isoformat()} ({today.strftime('%A')})",
        "shop_item_types": sorted(shop.catalog),
        "tailor_language": shop.language,
        "known_customers": known_customers[:50],
        "input_kind": kind,
        "detected_language": detected_language,
    }
    body = f"Context:\n{json.dumps(context, ensure_ascii=False, indent=1)}\n"
    if text:
        body += f"\nMessage ({kind}):\n<<<\n{text}\n>>>"
    else:
        body += "\nThe message is the photo above."
    blocks.append({"type": "text", "text": body})
    return blocks


def extract_order(
    client: Any,
    *,
    shop: Shop,
    today: date,
    text: str | None = None,
    images: list[tuple[bytes, str]] | None = None,
    kind: str = "text",  # text | voice | photo
    detected_language: str | None = None,
    known_customers: list[str] | None = None,
    model: str | None = None,
) -> dict:
    """Return a draft order dict (schema above) plus `checks` and merged `uncertain_fields`."""
    images = images or []
    if not text and not images:
        raise ExtractionError("nothing to extract: empty text and no images")
    response = client.messages.create(
        model=model or config.EXTRACT_MODEL,
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        output_config={
            "effort": config.EXTRACT_EFFORT,
            "format": {"type": "json_schema", "schema": order_schema(list(shop.catalog))},
        },
        messages=[
            {
                "role": "user",
                "content": _user_content(
                    text=text,
                    images=images,
                    kind=kind,
                    detected_language=detected_language,
                    today=today,
                    shop=shop,
                    known_customers=known_customers or [],
                ),
            }
        ],
    )
    if response.stop_reason == "refusal":
        raise ExtractionError("the model declined to process this message")
    if response.stop_reason == "max_tokens":
        raise ExtractionError("the response was cut off (max_tokens)")
    texts = [b.text for b in response.content if b.type == "text"]  # by type, never by index
    if not texts:
        raise ExtractionError(f"no JSON in response (stop_reason={response.stop_reason})")
    try:
        draft = json.loads(texts[-1])
    except json.JSONDecodeError as e:
        raise ExtractionError(f"invalid JSON from model: {e}") from e
    return post_check(draft, source_text=text if kind != "photo" else None, today=today)


# ------------------------------------------------------------------------------------ post-checks
_PUNCT = re.compile(r"[\s\W_]+", re.UNICODE)

# Plausible ranges in inches (cm values are converted first).
_RANGES = [
    (("bust", "chest"), 20, 60),
    (("waist",), 18, 56),
    (("hip", "seat"), 24, 64),
    (("shoulder",), 10, 24),
    (("neck",), 4, 20),
    (("sleeve", "arm"), 2, 32),
    (("length", "height"), 6, 70),
]


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").lower()
    return _PUNCT.sub(" ", s).strip()


def grounded(source: str | None, text: str) -> bool:
    """Does the quoted source appear in the message (ignoring case, spacing and punctuation)?"""
    if not source:
        return False
    src, hay = _norm(source), _norm(text)
    if not src:
        return False
    if src in hay:
        return True
    # Long quotes: accept if most words appear (transcripts get re-spaced).
    words = src.split()
    if len(words) >= 4:
        hits = sum(1 for w in words if w in hay)
        return hits / len(words) >= 0.8
    return False


def _parse_date(v: Any) -> date | None:
    try:
        return date.fromisoformat(str(v))
    except (TypeError, ValueError):
        return None


def post_check(draft: dict, *, source_text: str | None, today: date) -> dict:
    checks: list[dict] = []
    uncertain = list(dict.fromkeys(draft.get("uncertain_fields") or []))

    def flag(field: str, problem: str) -> None:
        checks.append({"field": field, "problem": problem})
        if field not in uncertain:
            uncertain.append(field)

    sourced_fields = {
        "customer.name": draft.get("customer", {}).get("name"),
        "customer.phone": draft.get("customer", {}).get("phone"),
        "delivery_date": draft.get("delivery_date"),
        "trial_date": draft.get("trial_date"),
        "price": draft.get("price"),
        "advance_paid": draft.get("advance_paid"),
    }
    # 1. Grounding (only for text / voice inputs; photo sources can't be string-checked).
    if source_text:
        for name, f in sourced_fields.items():
            if f and f.get("value") is not None and not grounded(f.get("source"), source_text):
                flag(name, "source quote not found in the message")
        for i, m in enumerate(draft.get("measurements") or []):
            if not grounded(m.get("source"), source_text):
                flag(f"measurements[{i}]", "source quote not found in the message")
        for i, it in enumerate(draft.get("items") or []):
            if not grounded(it.get("source"), source_text):
                flag(f"items[{i}]", "source quote not found in the message")

    # 2. Dates.
    for name in ("delivery_date", "trial_date"):
        f = draft.get(name) or {}
        if f.get("value") is None:
            continue
        d = _parse_date(f["value"])
        if d is None:
            flag(name, f"not a valid date: {f['value']!r}")
            f["value"] = None
        elif d < today:
            flag(name, "date is in the past")
        elif d > today + timedelta(days=180):
            flag(name, "date is more than 6 months away")
    if not (draft.get("delivery_date") or {}).get("value"):
        flag("delivery_date", "no delivery date; ask the customer")
    dd = _parse_date((draft.get("delivery_date") or {}).get("value"))
    td = _parse_date((draft.get("trial_date") or {}).get("value"))
    if dd and td and td > dd:
        flag("trial_date", "trial is after delivery")

    # 3. Items and measurements.
    items = draft.get("items") or []
    if not items:
        flag("items", "no garment found in the message")
    for i, it in enumerate(items):
        if not isinstance(it.get("qty"), int) or not 1 <= it["qty"] <= 50:
            flag(f"items[{i}]", "quantity looks wrong")
    for i, m in enumerate(draft.get("measurements") or []):
        val = m.get("value")
        inches = val / 2.54 if m.get("unit") == "cm" and isinstance(val, (int, float)) else val
        name = str(m.get("name", "")).lower()
        lo, hi = 1, 80
        for keys, a, b in _RANGES:
            if any(k in name for k in keys):
                lo, hi = a, b
                break
        if not isinstance(inches, (int, float)) or not lo <= inches <= hi:
            flag(f"measurements[{i}]", f"{m.get('name')} = {val} {m.get('unit')} looks implausible")
        if not isinstance(m.get("item_index"), int) or not 0 <= m["item_index"] < max(len(items), 1):
            flag(f"measurements[{i}]", "not linked to a garment")

    # 4. Money.
    price = (draft.get("price") or {}).get("value")
    adv = (draft.get("advance_paid") or {}).get("value")
    if isinstance(price, (int, float)) and isinstance(adv, (int, float)) and adv > price:
        flag("advance_paid", "advance is more than the price")
    for name, v in (("price", price), ("advance_paid", adv)):
        if isinstance(v, (int, float)) and v < 0:
            flag(name, "negative amount")

    # 5. Phone.
    phone = (draft.get("customer", {}).get("phone") or {}).get("value")
    if phone:
        digits = re.sub(r"\D", "", phone)
        if not (len(digits) == 10 or (len(digits) == 12 and digits.startswith("91"))):
            flag("customer.phone", "not a valid Indian mobile number")

    draft["uncertain_fields"] = uncertain
    draft["checks"] = checks
    return draft


# ------------------------------------------------------------------------------------ draft -> Order
@dataclass
class DraftConversion:
    order: Order | None
    missing: list[str]


def to_order(draft: dict, order_id: str = "new") -> DraftConversion:
    """Build an Order for the capacity check. Needs at least items and a delivery date."""
    missing = []
    items = [Item(i["type"], i.get("qty") or 1, i.get("notes", "")) for i in draft.get("items") or []]
    delivery = _parse_date((draft.get("delivery_date") or {}).get("value"))
    if not items:
        missing.append("items")
    if not delivery:
        missing.append("delivery_date")
    if missing:
        return DraftConversion(None, missing)
    cust = draft.get("customer", {})
    return DraftConversion(
        Order(
            id=order_id,
            customer=(cust.get("name") or {}).get("value") or "Customer",
            items=items,
            delivery_date=delivery,
            trial_date=_parse_date((draft.get("trial_date") or {}).get("value")),
            phone=(cust.get("phone") or {}).get("value") or "",
            language=cust.get("language", "te"),
            price=(draft.get("price") or {}).get("value"),
            advance_paid=(draft.get("advance_paid") or {}).get("value"),
            status="draft",
        ),
        [],
    )
