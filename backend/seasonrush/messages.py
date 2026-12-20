"""Words for people: the morning plan (for the tailor) and updates (for customers). PLAN.md §2.

Facts come from the deterministic plan. Claude only turns them into a few friendly sentences in
Telugu, Hindi or English. If Claude is slow, refuses, or fails, a fixed template is used, so the
morning plan and the Notify button always work.
"""

import json
import logging
import re
from datetime import date, datetime
from typing import Any

from seasonrush import config
from seasonrush.capacity import plan
from seasonrush.catalog import label
from seasonrush.models import Order, Shop
from seasonrush.views import money_to_collect, today_list

log = logging.getLogger(__name__)
LANG_NAMES = {"te": "Telugu", "hi": "Hindi", "en": "Indian English"}
NOTIFY_EVENTS = ("trial", "ready", "delay")


def _lang(lang: str | None) -> str:
    return lang if lang in LANG_NAMES else "en"


def _d(day: date | None, lang: str) -> str:
    if not day:
        return ""
    months = {
        "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec",
        "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर",
        "te": "జనవరి ఫిబ్రవరి మార్చి ఏప్రిల్ మే జూన్ జూలై ఆగస్టు సెప్టెంబర్ అక్టోబర్ నవంబర్ డిసెంబర్",
    }[_lang(lang)].split()
    return f"{day.day} {months[day.month - 1]}"


def numbers_ok(text: str, facts: dict) -> bool:
    """Every number in the text must be one of the facts (16.0 = 16, 27,250 = 27250)."""

    def nums(s: str) -> set[float]:
        return {float(n) for n in re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d)", "", s))}

    allowed = nums(json.dumps(facts, ensure_ascii=False, default=str))
    allowed |= {float(len(v)) for v in facts.values() if isinstance(v, list)}  # "5 jobs"
    return nums(text) <= allowed


def _tidy(v: Any) -> Any:
    """16.0 -> 16, so nobody reads out "sixteen point zero"."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, dict):
        return {k: _tidy(x) for k, x in v.items()}
    return [_tidy(x) for x in v] if isinstance(v, list) else v


def _write(
    client: Any,
    system: str,
    facts: dict,
    max_chars: int,
    model: str = config.MESSAGE_MODEL,
    timeout: float = config.MESSAGE_TIMEOUT_S,
) -> str | None:
    """One short plain-text answer from Claude, or None (caller falls back to the template)."""
    if client is None:
        return None
    try:
        resp = client.with_options(timeout=timeout, max_retries=1).messages.create(
            model=model,
            max_tokens=2000,
            system=system,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": json.dumps(_tidy(facts), ensure_ascii=False, default=str)}],
        )
    except Exception as e:  # noqa: BLE001 - any failure -> template
        log.warning("message model call failed: %s", e)
        return None
    if resp.stop_reason in ("refusal", "max_tokens"):
        return None
    text = " ".join(b.text for b in resp.content if b.type == "text").strip()
    if not text:
        return None
    if not numbers_ok(text, facts):
        log.warning("message has a number that is not in the facts, using the template: %s", text)
        return None
    return text[:max_chars]


# ------------------------------------------------------------------------------- morning plan
def morning_facts(shop: Shop, orders: list[Order], today: date) -> dict:
    lang = _lang(shop.language)
    p = plan(shop, orders, today)
    t = today_list(shop, orders, today, p)
    by_id = {o.id: o for o in orders}
    week = money_to_collect(orders, today, date.fromordinal(today.toordinal() + 6))
    return {
        "date": _d(today, lang),
        "weekday": today.strftime("%A"),
        "stitch_today": [
            {
                "customer": i.customer,
                "item": label(i.item_type, lang),
                "hours": i.hours,
                "finishes_today": i.finishes_today,
            }
            for i in t["items"]
        ],
        "hours_planned": t["hours_planned"],
        "hours_available": t["capacity"],
        "trials_today": [by_id[i].customer for i in t["trials"]],
        "deliveries_today": [
            {"customer": by_id[i].customer, "balance_due": by_id[i].balance_due} for i in t["deliveries"]
        ],
        "late_risk": [by_id[i].customer for i in t["at_risk"] if i in by_id],
        "money_to_collect_this_week": week["total"],
    }


def morning_template(f: dict, lang: str) -> str:
    lang = _lang(lang)
    n = len(f["stitch_today"])
    names = ", ".join(dict.fromkeys(i["customer"] for i in f["stitch_today"]))[:120]
    trials = ", ".join(f["trials_today"])
    dels = ", ".join(d["customer"] for d in f["deliveries_today"])
    late = ", ".join(f["late_risk"])
    if f["hours_available"] == 0:
        return {
            "te": "ఈరోజు సెలవు. విశ్రాంతి తీసుకోండి!",
            "hi": "आज छुट्टी है। आराम कीजिए!",
            "en": "Today is a holiday. Rest well!",
        }[lang]
    parts = {
        "te": [f"శుభోదయం! ఈరోజు {n} పనులు, {f['hours_planned']:g} గంటలు: {names}."],
        "hi": [f"सुप्रभात! आज {n} काम, {f['hours_planned']:g} घंटे: {names}."],
        "en": [f"Good morning! Today: {n} jobs, {f['hours_planned']:g} hours: {names}."],
    }[lang]
    if trials:
        parts.append({"te": f"ట్రయల్: {trials}.", "hi": f"ट्रायल: {trials}।", "en": f"Trials: {trials}."}[lang])
    if dels:
        parts.append({"te": f"డెలివరీ: {dels}.", "hi": f"डिलीवरी: {dels}।", "en": f"Deliveries: {dels}."}[lang])
    if late:
        parts.append(
            {
                "te": f"జాగ్రత్త: {late} ఆర్డర్ ఆలస్యం అవ్వొచ్చు.",
                "hi": f"ध्यान दें: {late} का ऑर्डर लेट हो सकता है।",
                "en": f"Careful: {late} may be late.",
            }[lang]
        )
    if f["money_to_collect_this_week"]:
        m = f["money_to_collect_this_week"]
        parts.append(
            {
                "te": f"ఈ వారం రావాల్సిన డబ్బు ₹{m:g}.",
                "hi": f"इस हफ़्ते ₹{m:g} लेने हैं।",
                "en": f"₹{m:g} to collect this week.",
            }[lang]
        )
    return " ".join(parts)


MORNING_SYSTEM = """You write the morning plan for a busy neighbourhood tailor in India. It will be read aloud.
Write in {language}, in the warm everyday spoken style a shop owner uses (code-mixed English words like
"blouse", "trial", "advance" are fine). 3 or 4 short sentences, under 70 words. Plain text only: no lists,
no markdown, no emoji. Use ONLY the facts in the JSON you are given; never invent names, numbers or dates.
Write every number in digits (16, not "sixteen"), exactly as in the facts. "hours_planned" is the total work today.
Use {language} words and script for everything, including weekdays and customer names. Say hours as "గంటలు" in Telugu and "घंटे" in Hindi.
Order: greeting + total work today; what to finish first; trials and deliveries; any late risk; money to collect."""


def build_morning(client: Any, shop: Shop, orders: list[Order], today: date) -> dict:
    lang = _lang(shop.language)
    facts = morning_facts(shop, orders, today)
    text = _write(
        client,
        MORNING_SYSTEM.format(language=LANG_NAMES[lang]),
        facts,
        600,
        config.MORNING_MODEL,
        config.MORNING_TIMEOUT_S,
    )
    return {
        "date": today.isoformat(),
        "lang": lang,
        "summary": text or morning_template(facts, lang),
        "by": "ai" if text else "template",
        "facts": facts,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }


# ------------------------------------------------------------------------------- customer updates
def notify_facts(shop: Shop, order: Order, event: str, new_date: date | None = None) -> dict:
    lang = _lang(order.language)
    return {
        "event": event,
        "shop": shop.name,
        "customer": order.customer,
        "items": [f"{i.qty} × {label(i.type, lang)}" for i in order.items],
        "delivery_date": _d(order.delivery_date, lang),
        "trial_date": _d(order.trial_date, lang) or None,
        "new_delivery_date": _d(new_date, lang) or None,
        "balance_due": order.balance_due,
    }


def notify_template(f: dict, lang: str) -> str:
    lang = _lang(lang)
    items = ", ".join(f["items"])
    bal = f["balance_due"]
    bal_txt = {
        "te": f" బాకీ ₹{bal:g}." if bal else "",
        "hi": f" बाकी ₹{bal:g}।" if bal else "",
        "en": f" Balance due ₹{bal:g}." if bal else "",
    }[lang]
    when = f["trial_date"] or {"te": "ఈరోజు", "hi": "आज", "en": "today"}[lang]
    msgs = {
        "trial": {
            "te": f"నమస్తే {f['customer']} గారు, మీ {items} ట్రయల్‌కి {when} రండి. – {f['shop']}",
            "hi": f"नमस्ते {f['customer']} जी, आपके {items} के ट्रायल के लिए {when} आइए। – {f['shop']}",
            "en": f"Hello {f['customer']}, please come for the trial of your {items} on {when}. – {f['shop']}",
        },
        "ready": {
            "te": f"నమస్తే {f['customer']} గారు, మీ {items} రెడీ అయింది. ఎప్పుడైనా తీసుకెళ్ళండి.{bal_txt} – {f['shop']}",
            "hi": f"नमस्ते {f['customer']} जी, आपका {items} तैयार है। कभी भी ले जाइए।{bal_txt} – {f['shop']}",
            "en": f"Hello {f['customer']}, your {items} is ready. Please collect it any time.{bal_txt} – {f['shop']}",
        },
        "delay": {
            "te": f"నమస్తే {f['customer']} గారు, క్షమించండి, మీ {items} {f['new_delivery_date'] or f['delivery_date']} న ఇస్తాము. – {f['shop']}",
            "hi": f"नमस्ते {f['customer']} जी, माफ़ कीजिए, आपका {items} {f['new_delivery_date'] or f['delivery_date']} को देंगे। – {f['shop']}",
            "en": f"Hello {f['customer']}, sorry, your {items} will be ready on {f['new_delivery_date'] or f['delivery_date']}. – {f['shop']}",
        },
    }
    return msgs[f["event"]][lang]


NOTIFY_SYSTEM = """You write a WhatsApp message from a tailor to their customer, in {language}.
1 to 3 short, polite, warm sentences, the way a neighbourhood tailor writes (respectful forms like
"garu"/"ji" where natural). Plain text, at most one emoji. Use ONLY the facts in the JSON; never invent
dates, prices or promises. Write every number in digits. Event meanings: "trial" = come for the fitting trial; "ready" = the clothes are
ready to collect (mention the balance due if there is one); "delay" = apologise, give the new date. End with
"– <shop name>"."""


def build_notify(client: Any, shop: Shop, order: Order, event: str, new_date: date | None = None) -> dict:
    if event not in NOTIFY_EVENTS:
        raise ValueError(f"event must be one of {', '.join(NOTIFY_EVENTS)}")
    lang = _lang(order.language)
    facts = notify_facts(shop, order, event, new_date)
    text = _write(client, NOTIFY_SYSTEM.format(language=LANG_NAMES[lang]), facts, 700)
    return {
        "text": text or notify_template(facts, lang),
        "by": "ai" if text else "template",
        "lang": lang,
    }
