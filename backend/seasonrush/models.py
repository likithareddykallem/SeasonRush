"""Core data types. Plain dataclasses so the capacity engine has no AWS or AI dependency."""

from dataclasses import dataclass, field
from datetime import date, timedelta

# Order statuses, in lifecycle order.
STATUSES = ("draft", "confirmed", "in_progress", "trial", "ready", "delivered", "cancelled")
OPEN_STATUSES = {"confirmed", "in_progress", "trial"}


@dataclass
class Shop:
    name: str
    language: str = "te"  # te | hi | en: language for the tailor's interface and morning plan
    hours_per_day: float = 9.0  # the owner's stitching hours on a workday
    helpers: int = 0
    helper_hours: float = 7.0  # stitching hours per helper per workday
    workdays: frozenset[int] = frozenset({0, 1, 2, 3, 4, 5})  # Mon=0 .. Sun=6
    holidays: frozenset[date] = frozenset()
    buffer_days: int = 1  # finish this many workdays before delivery (trial + fixes)
    catalog: dict[str, float] = field(default_factory=dict)  # item type -> hours of work per piece

    def capacity(self, day: date) -> float:
        if day.weekday() not in self.workdays or day in self.holidays:
            return 0.0
        return self.hours_per_day + self.helpers * self.helper_hours

    def is_workday(self, day: date) -> bool:
        return self.capacity(day) > 0

    def finish_by(self, delivery: date) -> date:
        """Last day work may happen: `buffer_days` workdays before delivery."""
        d = delivery
        remaining = self.buffer_days
        while remaining > 0:
            d -= timedelta(days=1)
            if self.is_workday(d):
                remaining -= 1
        if self.buffer_days == 0:
            return delivery
        return d

    def hours_for(self, item_type: str) -> float:
        return self.catalog.get(item_type, self.catalog.get("other", 3.0))


@dataclass
class Item:
    type: str
    qty: int = 1
    notes: str = ""
    hours_done: float = 0.0  # progress already made on this line


@dataclass
class Order:
    id: str
    customer: str
    items: list[Item]
    delivery_date: date
    status: str = "confirmed"
    trial_date: date | None = None
    phone: str = ""
    language: str = "te"
    price: float | None = None
    advance_paid: float | None = None
    created_seq: int = 0  # tie-breaker: earlier bookings first

    @property
    def balance_due(self) -> float | None:
        if self.price is None:
            return None
        return max(self.price - (self.advance_paid or 0.0), 0.0)
