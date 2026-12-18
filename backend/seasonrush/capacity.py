"""The "Can I really take this order?" engine (PLAN.md §3).

Deterministic Python, no AI: the tailor and the judges must be able to trust and inspect it.

1. Every open order becomes tasks (item x qty x hours), each due by its finish-by day
   (`buffer_days` workdays before delivery).
2. Tasks are planned earliest-deadline-first into each day's available hours, starting today.
   A task can be split across days.
3. A new order *fits* if, after adding it, the new order finishes on time and no existing order
   that was on time becomes late. Otherwise we search for the earliest delivery date that fits,
   and for a single existing order whose delivery could move a little to make the requested date work.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta

from seasonrush.models import OPEN_STATUSES, Order, Shop

HORIZON_DAYS = 90  # never plan further than this
SEARCH_DAYS = 21  # how far to look for a later delivery date
MAX_MOVE_DAYS = 3  # how far we may suggest moving someone else's delivery
EPS = 1e-6


@dataclass
class Task:
    order_id: str
    customer: str
    item_type: str
    piece: int  # 1-based piece number within the line
    hours: float
    due: date  # last day work may happen
    seq: int


@dataclass
class Plan:
    today: date
    allocations: dict[date, list[tuple[Task, float]]]  # day -> [(task, hours that day)]
    finish: dict[tuple[str, str, int], date]  # (order_id, item_type, piece) -> day it is finished
    late: set[str]  # order ids with any task finishing after its due day
    order_finish: dict[str, date]  # order id -> day its last task finishes
    unscheduled: set[str] = field(default_factory=set)  # orders that didn't fit within the horizon

    def hours_on(self, day: date) -> float:
        return sum(h for _, h in self.allocations.get(day, []))


@dataclass
class Verdict:
    fits: bool
    requested_date: date
    finish_by: date  # fits: last stitching day for the requested date; not: the deadline that breaks
    expected_finish: date | None  # when the new order would actually be done
    suggested_date: date | None  # earliest delivery date that fits (when not fits)
    move_suggestion: dict | None  # {"order_id", "customer", "from", "to"} if moving one order makes it fit
    booked_hours: float  # work due on or before finish_by, including the new order
    available_hours: float  # stitching hours from today to finish_by
    newly_late: list[str]  # existing orders that would become late if we accepted as requested

    def to_dict(self) -> dict:
        d = self.__dict__.copy()
        for k in ("requested_date", "finish_by", "expected_finish", "suggested_date"):
            d[k] = d[k].isoformat() if d[k] else None
        if self.move_suggestion:
            d["move_suggestion"] = {
                k: (v.isoformat() if isinstance(v, date) else v) for k, v in self.move_suggestion.items()
            }
        return d


def _tasks(shop: Shop, orders: list[Order]) -> list[Task]:
    tasks = []
    for o in orders:
        if o.status not in OPEN_STATUSES:
            continue
        due = shop.finish_by(o.delivery_date)
        for item in o.items:
            per_piece = shop.hours_for(item.type)
            done = item.hours_done
            for p in range(1, item.qty + 1):
                hours = per_piece
                if done > EPS:  # spread progress over pieces in order
                    used = min(done, hours)
                    hours -= used
                    done -= used
                if hours > EPS:
                    tasks.append(Task(o.id, o.customer, item.type, p, round(hours, 4), due, o.created_seq))
    tasks.sort(key=lambda t: (t.due, t.seq, t.order_id, t.item_type, t.piece))
    return tasks


def plan(shop: Shop, orders: list[Order], today: date, today_hours_left: float | None = None) -> Plan:
    """Earliest-deadline-first plan of all open work, starting today."""
    tasks = _tasks(shop, orders)
    allocations: dict[date, list[tuple[Task, float]]] = {}
    finish: dict[tuple[str, str, int], date] = {}
    late: set[str] = set()
    order_finish: dict[str, date] = {}
    unscheduled: set[str] = set()

    day = today
    left = shop.capacity(day) if today_hours_left is None else min(today_hours_left, shop.capacity(day))
    last_day = today + timedelta(days=HORIZON_DAYS)

    for t in tasks:
        need = t.hours
        while need > EPS:
            while left <= EPS:
                day += timedelta(days=1)
                if day > last_day:
                    break
                left = shop.capacity(day)
            if day > last_day:
                break
            used = min(need, left)
            allocations.setdefault(day, []).append((t, used))
            need -= used
            left -= used
        if need > EPS:  # ran past the horizon
            unscheduled.add(t.order_id)
            late.add(t.order_id)
            continue
        key = (t.order_id, t.item_type, t.piece)
        finish[key] = day
        if day > t.due:
            late.add(t.order_id)
        if t.order_id not in order_finish or day > order_finish[t.order_id]:
            order_finish[t.order_id] = day

    return Plan(today, allocations, finish, late, order_finish, unscheduled)


def _with_delivery(order: Order, delivery: date) -> Order:
    return Order(**{**order.__dict__, "delivery_date": delivery})


def _fits(shop, orders, new, today, today_hours_left, baseline_late) -> tuple[bool, Plan]:
    p = plan(shop, [*orders, new], today, today_hours_left)
    ok = new.id not in p.late and not (p.late - {new.id} - baseline_late)
    return ok, p


def available_hours(shop: Shop, start: date, end: date, today_hours_left: float | None = None) -> float:
    total, d = 0.0, start
    while d <= end:
        cap = shop.capacity(d)
        if d == start and today_hours_left is not None:
            cap = min(cap, today_hours_left)
        total += cap
        d += timedelta(days=1)
    return round(total, 2)


def _bottleneck(shop, orders, new, today, today_hours_left) -> date | None:
    """The deadline the new order overloads: its own if that breaks, else the earliest one it breaks."""
    with_new, without = _tasks(shop, [*orders, new]), _tasks(shop, orders)
    own = shop.finish_by(new.delivery_date)
    broken = []
    for d in sorted({t.due for t in with_new if t.due >= today}):
        avail = available_hours(shop, today, d, today_hours_left)
        over = sum(t.hours for t in with_new if t.due <= d) - avail
        before = sum(t.hours for t in without if t.due <= d) - avail
        if over > EPS and before <= EPS:
            broken.append(d)
    return own if own in broken else (broken[0] if broken else None)


def check_new_order(
    shop: Shop,
    orders: list[Order],
    new: Order,
    today: date,
    today_hours_left: float | None = None,
) -> Verdict:
    """Can the shop take `new` by its requested delivery date? If not, when, and what would help?"""
    new = Order(
        **{
            **new.__dict__,
            "status": "confirmed",
            "created_seq": max([o.created_seq for o in orders] + [0]) + 1,
        }
    )
    baseline = plan(shop, orders, today, today_hours_left)
    ok, p = _fits(shop, orders, new, today, today_hours_left, baseline.late)

    finish_by = shop.finish_by(new.delivery_date)
    if not ok:
        # Say which deadline actually breaks: it can be a later order's, pushed late by this one.
        finish_by = _bottleneck(shop, orders, new, today, today_hours_left) or finish_by
    booked = sum(t.hours for t in _tasks(shop, [*orders, new]) if t.due <= finish_by)
    avail = available_hours(shop, today, finish_by, today_hours_left) if finish_by >= today else 0.0

    suggested = None
    move = None
    newly_late: list[str] = []
    if not ok:
        newly_late = sorted(p.late - {new.id} - baseline.late)
        # 1. Earliest later delivery date that fits.
        for extra in range(1, SEARCH_DAYS + 1):
            candidate = new.delivery_date + timedelta(days=extra)
            if not shop.is_workday(candidate):
                continue  # don't promise a delivery on a closed day
            fits_later, _ = _fits(
                shop, orders, _with_delivery(new, candidate), today, today_hours_left, baseline.late
            )
            if fits_later:
                suggested = candidate
                break
        # 2. Would moving ONE existing, not-yet-started order by a few days make the requested date work?
        best = None
        for o in orders:
            if o.status != "confirmed" or any(i.hours_done > 0 for i in o.items):
                continue
            if o.delivery_date <= new.delivery_date:
                pass  # moving earlier-due orders is allowed; the tailor decides
            for shift in range(1, MAX_MOVE_DAYS + 1):
                moved_to = o.delivery_date + timedelta(days=shift)
                if not shop.is_workday(moved_to):
                    continue
                others = [_with_delivery(o, moved_to) if x.id == o.id else x for x in orders]
                fits_moved, _ = _fits(shop, others, new, today, today_hours_left, baseline.late)
                if fits_moved:
                    cand = (shift, o.delivery_date, o.id)
                    if best is None or cand < best[0]:
                        best = (
                            cand,
                            {
                                "order_id": o.id,
                                "customer": o.customer,
                                "from": o.delivery_date,
                                "to": moved_to,
                            },
                        )
                    break
        move = best[1] if best else None

    return Verdict(
        fits=ok,
        requested_date=new.delivery_date,
        finish_by=finish_by,
        expected_finish=p.order_finish.get(new.id),
        suggested_date=suggested,
        move_suggestion=move,
        booked_hours=round(booked, 2),
        available_hours=avail,
        newly_late=newly_late,
    )


def explain(v: Verdict, lang: str = "en") -> str:
    """One-line explanation for the tailor (English; the app translates the template)."""
    d = lambda x: f"{x.day} {x:%b}"
    if v.fits:
        return (
            f"Fits. You can finish by {d(v.finish_by)} and deliver on {d(v.requested_date)}. "
            f"({v.booked_hours:g} h of work booked, {v.available_hours:g} h available.)"
        )
    parts = [
        (
            f"Not by {d(v.requested_date)}. You have {v.booked_hours:g} h of work due by {d(v.finish_by)} "
            f"and only {v.available_hours:g} h available."
        )
    ]
    if v.suggested_date:
        parts.append(f"Offer {d(v.suggested_date)}.")
    if v.move_suggestion:
        m = v.move_suggestion
        parts.append(
            f"Or: {d(v.requested_date)} works if {m['customer']}'s order moves from "
            f"{d(m['from'])} to {d(m['to'])}."
        )
    return " ".join(parts)
