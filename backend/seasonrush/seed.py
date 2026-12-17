"""Demo data: a busy Hyderabad tailor in wedding season (PLAN.md §8, Day 3 "seed a realistic dataset").

Tuned so that on the demo day (Thu 17 Dec 2026) a new designer blouse wanted on Tue 22 Dec does
NOT fit, and a later date does. Replace the shop numbers with your real tailor's after the interview.
"""

from datetime import date

from seasonrush.catalog import TAILOR_PRESET
from seasonrush.models import Item, Order, Shop

DEMO_TODAY = date(2026, 12, 17)


def demo_shop() -> Shop:
    return Shop(
        name="Lakshmi Tailors",
        language="te",
        hours_per_day=9.0,
        helpers=1,
        helper_hours=7.0,
        workdays=frozenset({0, 1, 2, 3, 4, 5}),  # Sunday off
        buffer_days=1,
        catalog=dict(TAILOR_PRESET),
    )


def _o(
    seq, oid, customer, items, delivery, lang="te", status="confirmed", price=None, advance=None, phone=""
):
    return Order(
        id=oid,
        customer=customer,
        items=[Item(t, q, hours_done=h) for t, q, h in items],
        delivery_date=delivery,
        status=status,
        language=lang,
        price=price,
        advance_paid=advance,
        phone=phone,
        created_seq=seq,
    )


def demo_orders() -> list[Order]:
    d = lambda day: date(2026, 12, day)
    j = lambda day: date(2027, 1, day)
    return [
        _o(
            1,
            "o-101",
            "Swathi",
            [("designer_blouse", 2, 3.0)],
            d(18),
            price=3600,
            advance=1000,
            status="in_progress",
        ),
        _o(
            2,
            "o-102",
            "Ramesh",
            [("sherwani", 1, 4.0)],
            d(19),
            lang="hi",
            price=7500,
            advance=3000,
            status="in_progress",
        ),
        _o(3, "o-103", "Anitha", [("blouse", 3, 0.0)], d(19), price=2400, advance=800),
        _o(4, "o-104", "Farah", [("salwar_suit", 2, 0.0)], d(21), lang="hi", price=3200, advance=1000),
        _o(
            5, "o-105", "Kavya", [("lehenga", 1, 2.0)], d(22), price=12000, advance=5000, status="in_progress"
        ),
        _o(
            6,
            "o-106",
            "Priya",
            [("designer_blouse", 1, 0.0), ("saree_fall_pico", 2, 0.0)],
            d(22),
            price=2600,
            advance=500,
        ),
        _o(7, "o-107", "Sunil", [("kurta_pyjama", 2, 0.0)], d(22), lang="en", price=2800, advance=1000),
        _o(8, "o-108", "Meena", [("blouse", 2, 0.0), ("alteration", 3, 0.0)], d(22), price=2100, advance=600),
        _o(9, "o-109", "Divya", [("salwar_suit", 1, 0.0)], d(23), price=1600, advance=500),
        _o(10, "o-110", "Haritha", [("designer_blouse", 2, 0.0)], d(24), price=3600, advance=1000),
        _o(26, "o-126", "Keerthi", [("salwar_suit", 3, 0.0)], d(24), price=4800, advance=1500),
        _o(27, "o-127", "Ravi", [("kurta_pyjama", 2, 0.0)], d(23), lang="en", price=2800, advance=800),
        _o(11, "o-111", "Imran", [("sherwani", 1, 0.0)], d(26), lang="hi", price=7000, advance=2500),
        _o(12, "o-112", "Lavanya", [("blouse", 2, 0.0)], d(26), price=1600, advance=400),
        _o(13, "o-113", "Neha", [("lehenga", 1, 0.0)], d(30), lang="hi", price=11000, advance=4000),
        _o(14, "o-114", "Bhavani", [("salwar_suit", 2, 0.0)], d(30), price=3200, advance=1000),
        _o(15, "o-115", "Gopi", [("kurta", 3, 0.0)], d(31), price=2700, advance=900),
        _o(16, "o-116", "Sravani", [("designer_blouse", 2, 0.0)], j(2), price=3600, advance=1200),
        _o(17, "o-117", "Arjun", [("sherwani", 1, 0.0)], j(4), lang="en", price=8000, advance=3000),
        _o(18, "o-118", "Pooja", [("blouse", 3, 0.0)], j(5), lang="hi", price=2400, advance=600),
        _o(19, "o-119", "Rani", [("alteration", 4, 0.0)], d(20 + 1), price=400, advance=0),
        _o(20, "o-120", "Teja", [("kurta_pyjama", 1, 0.0)], j(6), price=1400, advance=500),
        _o(21, "o-121", "Shirisha", [("lehenga", 1, 0.0)], j(9), price=13000, advance=5000),
        _o(22, "o-122", "Vamsi", [("kurta", 2, 0.0)], j(7), price=1800, advance=600),
        _o(23, "o-123", "Asha", [("blouse", 1, 2.5)], d(17), status="trial", price=800, advance=800),
        _o(24, "o-124", "Nirmala", [("saree_fall_pico", 3, 0.0)], d(23), price=450, advance=0),
        _o(25, "o-125", "Zoya", [("salwar_suit", 1, 0.0)], j(8), lang="hi", price=1600, advance=500),
    ]


def demo_new_order() -> Order:
    """The order arriving in the demo: Telugu voice note, designer blouse wanted on the 22nd."""
    return Order(
        id="new",
        customer="Sneha",
        items=[Item("designer_blouse", 1)],
        delivery_date=date(2026, 12, 22),
        language="te",
        price=1800,
        advance_paid=500,
        status="draft",
    )
