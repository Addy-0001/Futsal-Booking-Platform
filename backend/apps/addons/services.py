"""Putting add-ons on a booking.

One entry point, `set_order`, used by the public site, the venue counter and the
platform panel alike, so the rules about what may be ordered live in one place.
"""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import AddOn, BookingAddOn


def available_for(court):
    """The catalogue a booking on this court may order from.

    Sport-specific items only show on their own sport, so a badminton booking is
    never offered futsal bibs.
    """
    return AddOn.objects.filter(
        Q(sport__isnull=True) | Q(sport_id=court.sport_id),
        venue_id=court.venue_id,
        is_active=True,
    )


@transaction.atomic
def set_order(booking, items, *, allow_past=False):
    """Replace a booking's order with `items`.

    `items` is a list of `{"addon": id, "quantity": n}`. A quantity of zero drops
    the line, so the caller can send its whole basket without diffing.

    Replace rather than append: the public picker and the counter both send the
    order they believe is current, and appending would double it on a retry.
    """
    if not allow_past and booking.end_at <= timezone.now():
        raise ValidationError({"detail": "That game is over."})

    catalogue = {a.id: a for a in available_for(booking.court)}
    wanted = {}

    for item in items:
        try:
            addon_id = int(item["addon"])
            quantity = int(item.get("quantity", 1))
        except (KeyError, TypeError, ValueError):
            raise ValidationError({"addons": "Each line needs an addon and a quantity."})

        if quantity <= 0:
            continue

        addon = catalogue.get(addon_id)
        if addon is None:
            raise ValidationError(
                {"addons": "That extra is not available for this booking."}
            )
        if quantity > addon.max_per_booking:
            raise ValidationError(
                {"addons": f"{addon.name}: at most {addon.max_per_booking} per booking."}
            )
        # Sending the same item twice is a basket bug, not two orders.
        wanted[addon_id] = quantity

    booking.addon_lines.exclude(addon_id__in=wanted).delete()

    existing = {line.addon_id: line for line in booking.addon_lines.all()}
    for addon_id, quantity in wanted.items():
        addon = catalogue[addon_id]
        line = existing.get(addon_id)
        if line is None:
            BookingAddOn.objects.create(
                booking=booking,
                addon=addon,
                quantity=quantity,
                # Snapshotted, like the booking's own price.
                unit_price=addon.price,
                name_at_time=addon.label,
            )
        elif line.quantity != quantity:
            line.quantity = quantity
            line.save(update_fields=["quantity"])

    return list(booking.addon_lines.select_related("addon"))


def quote_order(court, items):
    """What an order would cost, without touching a booking.

    Lets the public picker show a running total before anything is booked.
    """
    catalogue = {a.id: a for a in available_for(court)}
    total = 0
    lines = []
    for item in items or []:
        addon = catalogue.get(int(item.get("addon", 0) or 0))
        quantity = int(item.get("quantity", 0) or 0)
        if addon is None or quantity <= 0:
            continue
        quantity = min(quantity, addon.max_per_booking)
        line_total = addon.price * quantity
        total += line_total
        lines.append(
            {
                "addon": addon.id,
                "name": addon.label,
                "quantity": quantity,
                "unit_price": addon.price,
                "line_total": line_total,
            }
        )
    return {"lines": lines, "total": total}
