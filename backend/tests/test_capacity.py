import random
from datetime import date, timedelta

import pytest
from seasonrush.capacity import check_new_order, explain, plan
from seasonrush.models import Item, Order, Shop
from seasonrush.seed import DEMO_TODAY, demo_new_order, demo_orders, demo_shop
from seasonrush.views import season_pulse

MON = date(2026, 12, 14)  # a Monday


def shop(**kw):
    base = {
        "name": "T",
        "hours_per_day": 8,
        "helpers": 0,
        "buffer_days": 0,
        "catalog": {"blouse": 4, "lehenga": 12, "other": 3},
    }
    return Shop(**{**base, **kw})


def order(oid, item, qty, delivery, seq=0, done=0.0, status="confirmed"):
    return Order(oid, oid, [Item(item, qty, hours_done=done)], delivery, status=status, created_seq=seq)


def test_capacity_respects_workdays_holidays_and_helpers():
    s = shop(helpers=2, helper_hours=6, holidays=frozenset({MON}))
    assert s.capacity(MON) == 0
    assert s.capacity(MON + timedelta(days=1)) == 8 + 12
    assert s.capacity(MON + timedelta(days=6)) == 0  # Sunday


def test_finish_by_skips_closed_days():
    s = shop(buffer_days=1)
    assert s.finish_by(date(2026, 12, 21)) == date(2026, 12, 19)  # Mon delivery -> Sat (Sun closed)
    assert shop(buffer_days=0).finish_by(MON) == MON


def test_edf_plans_earliest_deadline_first_and_splits_work():
    s = shop()
    p = plan(
        s,
        [order("late", "lehenga", 1, MON + timedelta(days=5), seq=1), order("soon", "blouse", 1, MON, seq=2)],
        MON,
    )
    first = p.allocations[MON][0][0]
    assert first.order_id == "soon"
    assert p.order_finish["late"] == MON + timedelta(days=1)  # 4 + 12 h over two 8 h days
    assert not p.late


def test_progress_reduces_remaining_work():
    p = plan(shop(), [order("a", "lehenga", 1, MON, done=10)], MON)
    assert p.hours_on(MON) == pytest.approx(2)


def test_closed_orders_are_ignored():
    p = plan(shop(), [order("a", "lehenga", 1, MON, status="delivered")], MON)
    assert p.allocations == {}


def test_fits_when_there_is_room():
    v = check_new_order(shop(), [], order("n", "blouse", 1, MON + timedelta(days=1)), MON)
    assert v.fits and v.suggested_date is None and v.expected_finish == MON


def test_not_fits_suggests_earliest_date_and_explains():
    s = shop()
    existing = [order("a", "lehenga", 1, MON + timedelta(days=1), seq=1)]  # fills Mon + half Tue
    v = check_new_order(s, existing, order("n", "blouse", 2, MON + timedelta(days=1)), MON)
    assert not v.fits
    assert v.booked_hours == 20 and v.available_hours == 16
    assert v.suggested_date == MON + timedelta(days=2)
    assert "Offer" in explain(v)


def test_new_order_must_not_make_existing_orders_late():
    s = shop()
    existing = [order("a", "blouse", 2, MON + timedelta(days=1), seq=1)]  # 8 h due Tue
    # A rush order due today (Mon, 8 h) would push "a" late? 8 + 8 = 16 h by Tue = exactly fits.
    assert check_new_order(s, existing, order("n", "blouse", 2, MON), MON).fits
    # 12 h due today does not fit in an 8 h day.
    v = check_new_order(s, existing, order("n", "lehenga", 1, MON), MON)
    assert not v.fits


def test_move_suggestion_only_for_unstarted_orders():
    s = shop()
    a = order("a", "blouse", 2, MON, seq=1)  # 8 h today, not started
    v = check_new_order(s, [a], order("n", "blouse", 1, MON), MON)
    assert not v.fits
    assert v.move_suggestion and v.move_suggestion["order_id"] == "a"
    started = order("a", "blouse", 2, MON, seq=1, done=1)
    assert check_new_order(s, [started], order("n", "blouse", 1, MON), MON).move_suggestion is None


def test_already_late_orders_dont_block_new_ones():
    s = shop()
    hopeless = order("x", "lehenga", 3, MON, seq=1)  # 36 h due today: already late
    v = check_new_order(s, [hopeless], order("n", "blouse", 1, MON + timedelta(days=10)), MON)
    assert v.fits


def test_demo_story():
    """The pitch: designer blouse for the 22nd doesn't fit; offer the 25th; Priya's could move."""
    v = check_new_order(demo_shop(), demo_orders(), demo_new_order(), DEMO_TODAY)
    assert not v.fits
    assert v.suggested_date == date(2026, 12, 25)
    assert v.move_suggestion["customer"] == "Priya"
    assert not plan(demo_shop(), demo_orders(), DEMO_TODAY).late  # nobody is late before the new order


@pytest.mark.parametrize("seed", range(40))
def test_pulse_agrees_with_check(seed):
    """Season Pulse promisable hours must agree exactly with the capacity check."""
    rnd = random.Random(seed)
    s = shop(helpers=rnd.randint(0, 1), buffer_days=rnd.randint(0, 1))
    types = ["blouse", "lehenga", "other"]
    orders = [
        order(f"o{i}", rnd.choice(types), rnd.randint(1, 2), MON + timedelta(days=rnd.randint(1, 20)), seq=i)
        for i in range(rnd.randint(3, 12))
    ]
    if plan(s, orders, MON).late:
        return  # the equivalence assumes nothing is late already
    pulse = {d.day: d for d in season_pulse(s, orders, MON, days=21)}
    for _ in range(5):
        d = MON + timedelta(days=rnd.randint(1, 20))
        if not s.is_workday(d):
            continue
        item = rnd.choice(types)
        fits = check_new_order(s, orders, order("n", item, 1, d), MON).fits
        assert fits == (s.hours_for(item) <= pulse[d].promisable_hours + 1e-6), (d, item)


@pytest.mark.parametrize("seed", range(40))
def test_refusal_numbers_really_are_over(seed):
    """'Not by X: N h due, only M h available' must always show N > M, even when the break is a later order."""
    rnd = random.Random(1000 + seed)
    s = shop(helpers=rnd.randint(0, 1), buffer_days=rnd.randint(0, 1))
    types = ["blouse", "lehenga", "other"]
    orders = [
        order(f"o{i}", rnd.choice(types), rnd.randint(1, 3), MON + timedelta(days=rnd.randint(1, 20)), seq=i)
        for i in range(rnd.randint(5, 14))
    ]
    if plan(s, orders, MON).late:
        return
    for _ in range(5):
        d = MON + timedelta(days=rnd.randint(1, 20))
        v = check_new_order(s, orders, order("n", rnd.choice(types), rnd.randint(1, 2), d), MON)
        if not v.fits:
            assert v.booked_hours > v.available_hours, (d, v)


def test_pulse_colour_matches_what_it_says():
    """A date the app calls 'nothing more fits' (< 0.5 h) must be red, not orange."""
    for d in season_pulse(demo_shop(), demo_orders(), DEMO_TODAY, days=35):
        if d.status != "closed" and d.promisable_hours < 0.5:
            assert d.status == "full", d
