from datetime import date

from seasonrush.seed import DEMO_TODAY, demo_orders, demo_shop
from seasonrush.views import money_to_collect, season_pulse, today_list, whatsapp_link


def test_today_list_fills_the_day():
    t = today_list(demo_shop(), demo_orders(), DEMO_TODAY)
    assert t["hours_planned"] == t["capacity"] == 16
    assert t["items"][0].customer == "Swathi"  # earliest delivery first
    assert t["deliveries"] == ["o-123"]


def test_pulse_marks_sundays_closed_and_busy_week_full():
    days = {d.day: d for d in season_pulse(demo_shop(), demo_orders(), DEMO_TODAY)}
    assert days[date(2026, 12, 20)].status == "closed"
    assert days[date(2026, 12, 22)].status in {"full", "almost_full"}
    assert days[date(2026, 12, 29)].status == "free"


def test_money_to_collect():
    m = money_to_collect(demo_orders(), DEMO_TODAY, date(2026, 12, 19))
    # Swathi 2600 + Ramesh 4500 + Anitha 1600 (Asha has paid in full)
    assert m["total"] == 8700


def test_whatsapp_link_adds_country_code_and_encodes_text():
    url = whatsapp_link("98765 43210", "మీ బ్లౌజ్ రెడీ!")
    assert url.startswith("https://wa.me/919876543210?text=")
    assert " " not in url
