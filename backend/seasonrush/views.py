"""Read-only views built from the plan: Season Pulse calendar, Today's list, money to collect,
and WhatsApp click-to-chat links. Pure Python, no AI."""

from dataclasses import dataclass
from datetime import date, timedelta
from urllib.parse import quote

from seasonrush.capacity import Plan, plan
from seasonrush.catalog import label
from seasonrush.models import OPEN_STATUSES, Order, Shop


# ---------------------------------------------------------------- Season Pulse (30-day calendar)
@dataclass
class PulseDay:
    day: date
    capacity: float
    promisable_hours: float  # extra work you could still accept for delivery on this day
    status: str  # closed | free | busy | almost_full | full
    deliveries: list[str]  # order ids delivering this day
    late_risk: bool  # an existing order due around here is already late


def season_pulse(shop: Shop, orders: list[Order], today: date, days: int = 30) -> list[PulseDay]:
    """For each day as a *delivery date*: how many more hours of work can the shop still promise?

    With splittable work and earliest-deadline-first scheduling, a set of jobs is feasible iff for
    every deadline e: work due by e <= hours available from today to e. So the extra work we can add
    with deadline f is min over deadlines e >= f of (available(today..e) - work_due_by(e)).
    """
    from seasonrush.capacity import _tasks, available_hours  # local import to avoid a cycle

    tasks = _tasks(shop, orders)
    p = plan(shop, orders, today)
    horizon = today + timedelta(days=days + 7)
    deadlines = sorted({t.due for t in tasks if t.due <= horizon} | {horizon})

    def slack(e: date) -> float:
        if e < today:
            return -sum(t.hours for t in tasks if t.due <= e)
        return available_hours(shop, today, e) - sum(t.hours for t in tasks if t.due <= e)

    slacks = {e: slack(e) for e in deadlines}
    out = []
    for i in range(days):
        d = today + timedelta(days=i)
        cap = shop.capacity(d)
        f = shop.finish_by(d)
        candidates = [slack(f)] + [v for e, v in slacks.items() if e >= f]
        free = round(max(min(candidates), 0.0), 2)
        deliveries = sorted(o.id for o in orders if o.delivery_date == d and o.status in OPEN_STATUSES)
        late = any(oid in p.late for oid in deliveries)
        if cap == 0:
            status = "closed"
        elif free < 0.5:  # less than half an hour: nothing real fits (the app says so too)
            status = "full"
        elif free < 3:
            status = "almost_full"
        elif free < 8:
            status = "busy"
        else:
            status = "free"
        out.append(PulseDay(d, cap, free, status, deliveries, late))
    return out


# ---------------------------------------------------------------- Today's stitching list
@dataclass
class TodayItem:
    order_id: str
    customer: str
    item: str
    hours: float
    delivery: date
    finishes_today: bool
    item_type: str = ""
    piece: int = 1


def today_list(shop: Shop, orders: list[Order], today: date, p: Plan | None = None) -> dict:
    p = p or plan(shop, orders, today)
    by_id = {o.id: o for o in orders}
    items: list[TodayItem] = []
    for task, hours in p.allocations.get(today, []):
        finishes = p.finish.get((task.order_id, task.item_type, task.piece)) == today
        items.append(
            TodayItem(
                task.order_id,
                task.customer,
                label(task.item_type, shop.language),
                round(hours, 2),
                by_id[task.order_id].delivery_date,
                finishes,
                task.item_type,
                task.piece,
            )
        )
    trials = [o for o in orders if o.trial_date == today and o.status in OPEN_STATUSES | {"trial"}]
    deliveries = [
        o for o in orders if o.delivery_date == today and o.status not in {"delivered", "cancelled"}
    ]
    return {
        "date": today,
        "items": items,
        "trials": [o.id for o in trials],
        "deliveries": [o.id for o in deliveries],
        "at_risk": sorted(p.late),
        "hours_planned": round(sum(i.hours for i in items), 2),
        "capacity": shop.capacity(today),
    }


# ---------------------------------------------------------------- Money
def money_to_collect(orders: list[Order], start: date, end: date) -> dict:
    """Balance due on orders delivering between start and end (inclusive)."""
    rows = [
        (o.id, o.customer, o.delivery_date, o.balance_due)
        for o in orders
        if o.status not in {"delivered", "cancelled"} and start <= o.delivery_date <= end and o.balance_due
    ]
    return {"total": round(sum(r[3] for r in rows), 2), "orders": rows}


# ---------------------------------------------------------------- WhatsApp click-to-chat
def whatsapp_link(phone: str, text: str) -> str:
    """https://wa.me/<digits>?text=... (no WhatsApp API needed; the tailor taps Send).

    Indian 10-digit numbers get the 91 country code.
    """
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits
    base = f"https://wa.me/{digits}" if digits else "https://wa.me/"
    return f"{base}?text={quote(text)}"
