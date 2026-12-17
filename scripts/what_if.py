"""Try the capacity check and Season Pulse on the demo shop, no AWS or AI needed.

python scripts/what_if.py                                   # the demo order: designer blouse on 22 Dec
python scripts/what_if.py --item lehenga --date 2026-12-28
python scripts/what_if.py --item blouse --qty 2 --date 2026-12-21 --pulse
"""

import argparse
from datetime import date

import _bootstrap  # noqa: F401
from seasonrush.capacity import check_new_order, explain
from seasonrush.models import Item, Order
from seasonrush.seed import DEMO_TODAY, demo_orders, demo_shop
from seasonrush.views import money_to_collect, season_pulse, today_list

ICON = {"closed": "·", "free": "🟢", "busy": "🟡", "almost_full": "🟠", "full": "🔴"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--item", default="designer_blouse")
    ap.add_argument("--qty", type=int, default=1)
    ap.add_argument("--date", default="2026-12-22")
    ap.add_argument("--pulse", action="store_true", help="show the 30-day Season Pulse and today's list")
    a = ap.parse_args()

    shop, orders, today = demo_shop(), demo_orders(), DEMO_TODAY
    if a.item not in shop.catalog:
        ap.error(f"--item must be one of: {', '.join(sorted(shop.catalog))}")
    new = Order("new", "New customer", [Item(a.item, a.qty)], date.fromisoformat(a.date), status="draft")
    v = check_new_order(shop, orders, new, today)
    print(f"{shop.name} · today {today:%a %d %b} · {len(orders)} open orders")
    print(f"New: {a.qty} × {a.item} by {new.delivery_date:%a %d %b}")
    print(("✅ " if v.fits else "⚠️  ") + explain(v))

    if a.pulse:
        print("\nSeason Pulse: hours you can still promise, by delivery date")
        for d in season_pulse(shop, orders, today):
            bar = "▇" * min(int(d.promisable_hours / 2), 40) if d.capacity else ""
            n = f"  ({len(d.deliveries)} deliveries)" if d.deliveries else ""
            print(f"  {d.day:%a %d %b} {ICON[d.status]} {d.promisable_hours:>6.1f} h {bar}{n}")
        t = today_list(shop, orders, today)
        print(f"\nToday ({t['hours_planned']} h planned of {t['capacity']} h):")
        for it in t["items"]:
            print(
                f"  - {it.customer}: {it.item} {it.hours:g} h"
                + ("  ✓ finishes today" if it.finishes_today else "")
            )
        m = money_to_collect(orders, today, date(2026, 12, 24))
        print(f"\nBalance to collect by 24 Dec: ₹{m['total']:,.0f} from {len(m['orders'])} orders")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
