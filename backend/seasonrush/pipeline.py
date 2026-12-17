"""IngestWorkflow steps (PLAN.md §2). Step Functions calls these through handlers/ingest.py;
the local dev server runs them inline. Every step writes `stage` so the app can show progress:

    listening (audio) -> reading -> checking -> ready      (or failed, with a reason)

State passed between steps stays small: ids, the S3 key and the transcript. The draft itself
is saved on the order record.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from seasonrush.capacity import check_new_order, explain
from seasonrush.extract import extract_order, to_order
from seasonrush.models import Shop
from seasonrush.seed import demo_shop
from seasonrush.store import Store, orders_of
from seasonrush.transcribe import MEDIA_FORMATS

IMAGE_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


@dataclass
class Deps:
    store: Store
    today: Callable[[], date]
    claude: Callable[[], Any] = lambda: None  # lazily built client
    read_blob: Callable[[str], bytes] = lambda key: b""
    transcribe: Callable[[str], dict] = lambda key: {}
    presign_put: Callable[[str, str], str] = lambda key, content_type: ""
    start_ingest: Callable[[dict], None] = lambda state: None


def kind_of(key: str | None) -> str:
    if not key:
        return "text"
    ext = Path(key).suffix.lower()
    if ext in MEDIA_FORMATS:
        return "voice"
    if ext in IMAGE_TYPES:
        return "photo"
    if ext == ".txt":
        return "text"
    raise ValueError(f"unsupported file type {ext!r}")


def ensure_shop(store: Store) -> Shop:
    shop = store.get_shop()
    if shop is None:
        shop = demo_shop()
        store.put_shop(shop)
    return shop


# ------------------------------------------------------------------------------------------- steps
def step_transcribe(deps: Deps, state: dict) -> dict:
    deps.store.update_record(state["orderId"], stage="listening")
    tr = deps.transcribe(state["key"])
    deps.store.update_record(state["orderId"], transcript=tr["text"], language=tr.get("language"))
    return {**state, "text": tr["text"], "language": tr.get("language")}


def step_extract(deps: Deps, state: dict) -> dict:
    oid = state["orderId"]
    deps.store.update_record(oid, stage="reading")
    shop = ensure_shop(deps.store)
    text, images = state.get("text"), []
    if state["kind"] == "photo":
        ext = Path(state["key"]).suffix.lower()
        images = [(deps.read_blob(state["key"]), IMAGE_TYPES[ext])]
    elif state["kind"] == "text" and text is None and state.get("key"):
        text = deps.read_blob(state["key"]).decode("utf-8", errors="replace")
    known = sorted({o.customer for o in orders_of(deps.store.list_records())})
    draft = extract_order(
        deps.claude(),
        shop=shop,
        today=deps.today(),
        text=text,
        images=images,
        kind=state["kind"],
        detected_language=state.get("language"),
        known_customers=known,
    )
    deps.store.update_record(oid, draft=draft)
    return {"orderId": oid, "kind": state["kind"]}  # drop the transcript: it's saved on the record


def verdict_for(deps: Deps, draft: dict, order_id: str, delivery: str | None = None) -> dict:
    """Capacity verdict for a draft (optionally with a different delivery date)."""
    if delivery:
        draft = {**draft, "delivery_date": {**(draft.get("delivery_date") or {}), "value": delivery}}
    conv = to_order(draft, order_id)
    if conv.order is None:
        return {"missing": conv.missing}
    shop = ensure_shop(deps.store)
    others = [o for o in orders_of(deps.store.list_records()) if o.id != order_id]
    v = check_new_order(shop, others, conv.order, deps.today())
    names = {o.id: o.customer for o in others}
    return {
        **v.to_dict(),
        "newly_late_names": [names.get(i, i) for i in v.newly_late],  # tailors know names, not ids
        "text": explain(v),
        "missing": [],
    }


def step_check(deps: Deps, state: dict) -> dict:
    oid = state["orderId"]
    deps.store.update_record(oid, stage="checking")
    rec = deps.store.get_record(oid) or {}
    verdict = verdict_for(deps, rec.get("draft") or {}, oid)
    deps.store.update_record(oid, verdict=verdict, stage="ready")
    return {"orderId": oid, "fits": verdict.get("fits")}


def step_fail(deps: Deps, state: dict) -> dict:
    """Catch-all from Step Functions: {"orderId", "error": {"Error", "Cause"}}."""
    err = state.get("error") or {}
    reason = err.get("Error", "Error")
    try:
        cause = json.loads(err.get("Cause") or "{}")
        reason = cause.get("errorMessage") or reason
    except (json.JSONDecodeError, AttributeError):
        reason = err.get("Cause") or reason
    deps.store.update_record(state["orderId"], stage="failed", error=str(reason)[:500])
    return {"orderId": state["orderId"], "failed": True}


STEPS = {"transcribe": step_transcribe, "extract": step_extract, "check": step_check, "fail": step_fail}


def run_inline(deps: Deps, state: dict) -> None:
    """The same order of steps as the state machine (local dev server and tests)."""
    try:
        if state["kind"] == "voice":
            state = step_transcribe(deps, state)
        state = step_extract(deps, state)
        step_check(deps, state)
    except Exception as e:  # noqa: BLE001 - mirror the Step Functions Catch
        step_fail(
            deps,
            {
                "orderId": state["orderId"],
                "error": {"Error": type(e).__name__, "Cause": json.dumps({"errorMessage": str(e)})},
            },
        )
