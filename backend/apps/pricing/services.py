"""Turning a slot into a price.

One resolver, used by the public picker, the admin grid, and booking creation,
so a player is never quoted one number and charged another.
"""

from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

from .models import AppliesOn, Holiday, PriceRule, RuleKind

RUPEE = Decimal("0.01")


def money(value):
    return Decimal(value).quantize(RUPEE, rounding=ROUND_HALF_UP)


def holiday_dates(venue, dates):
    """Which of `dates` this venue treats as a holiday."""
    return set(
        Holiday.objects.filter(venue=venue, date__in=list(dates)).values_list("date", flat=True)
    )


def rules_for(venue):
    """All live rules for a venue, fetched once and reused across a day's slots."""
    return list(PriceRule.objects.filter(venue=venue, is_active=True).select_related("court"))


def quote(court, start, end, *, rules=None, holidays=None):
    """Price one booking window.

    Returns `{"amount": Decimal, "breakdown": {...}}`, or `amount: None` when the
    venue has not set a rate for that time. A missing price is not free; callers
    must decide whether to allow the booking.

    The breakdown is stored on the booking so a disputed bill can be explained
    months later, even after the rules have changed.
    """
    venue = court.venue
    if rules is None:
        rules = rules_for(venue)
    local_start = timezone.localtime(start)
    local_end = timezone.localtime(end)

    if holidays is None:
        holidays = holiday_dates(venue, {local_start.date()})
    is_holiday = local_start.date() in holidays

    # Only rules for this court or for the whole venue.
    applicable = [
        r for r in rules if r.court_id in (None, court.pk) and r.matches(local_start, is_holiday)
    ]

    hours = Decimal((local_end - local_start).total_seconds()) / Decimal(3600)

    # A fixed price wins outright and skips every surcharge. This is the escape
    # hatch for a venue that would rather name a number than reason about
    # multiples of a normal day.
    overrides = [r for r in applicable if r.kind == RuleKind.OVERRIDE]
    if overrides:
        chosen = max(overrides, key=lambda r: (r.specificity, r.amount))
        amount = money(chosen.amount * hours)
        return {
            "amount": amount,
            "breakdown": {
                "base_rule": chosen.name or chosen.get_applies_on_display(),
                "fixed_price": True,
                "hourly_rate": str(chosen.amount),
                "hours": str(hours.normalize()),
                "subtotal": str(amount),
                "surcharges": [],
                "surcharges_skipped": sorted(
                    r.name or r.get_applies_on_display()
                    for r in applicable
                    if r.kind == RuleKind.SURCHARGE
                ),
                "total": str(amount),
                "is_holiday": is_holiday,
                "priced_at": timezone.now().isoformat(),
            },
        }

    bases = [r for r in applicable if r.kind == RuleKind.BASE]
    if not bases:
        return {"amount": None, "breakdown": {"reason": "No rate set for this time."}}

    # Most specific base wins; ties break on the higher rate, so a venue that
    # writes two overlapping rules never undercharges by accident.
    base = max(bases, key=lambda r: (r.specificity, r.amount))

    amount = money(base.amount * hours)

    surcharges = [r for r in applicable if r.kind == RuleKind.SURCHARGE]
    applied = []
    for rule in sorted(surcharges, key=lambda r: -r.specificity):
        before = amount
        amount = money(amount * rule.multiplier)
        applied.append(
            {
                "name": rule.name or rule.get_applies_on_display(),
                "multiplier": str(rule.multiplier),
                "from": str(before),
                "to": str(amount),
            }
        )

    return {
        "amount": amount,
        "breakdown": {
            "base_rule": base.name or base.get_applies_on_display(),
            "fixed_price": False,
            "hourly_rate": str(base.amount),
            "hours": str(hours.normalize()),
            "subtotal": str(money(base.amount * hours)),
            "surcharges": applied,
            "total": str(amount),
            "is_holiday": is_holiday,
            "priced_at": timezone.now().isoformat(),
        },
    }


def advance_due(venue, amount):
    """What the venue expects up front, given a booking total.

    Advisory only. There is no gateway, so staff record it when it arrives.
    """
    if amount is None or venue.advance_type == "none":
        return Decimal("0.00")
    if venue.advance_type == "flat":
        return money(min(venue.advance_value, amount))
    return money(amount * venue.advance_value / Decimal(100))


def day_prices(court, slots, rules=None, holidays=None):
    """Attach a price to each slot from `day_slots()`.

    Takes the rules and holiday set as arguments so a whole day costs one query
    rather than one per slot.
    """
    venue = court.venue
    if rules is None:
        rules = rules_for(venue)
    if holidays is None:
        holidays = holiday_dates(
            venue, {timezone.localtime(s["start_at"]).date() for s in slots}
        )

    for slot in slots:
        priced = quote(
            court, slot["start_at"], slot["end_at"], rules=rules, holidays=holidays
        )
        slot["price"] = priced["amount"]
    return slots
