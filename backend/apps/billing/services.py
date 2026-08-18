"""Deciding what a venue owes the platform.

One rule, in one place: a booking made away from the venue earns commission; a
booking taken at the counter does not. Everything else here is bookkeeping.
"""

from decimal import ROUND_HALF_UP, Decimal

from apps.bookings.models import Source

from .models import CommissionEntry, EntryReason

RUPEE = Decimal("0.01")


def money(value):
    return Decimal(value).quantize(RUPEE, rounding=ROUND_HALF_UP)


def is_commissionable(booking):
    """Does the platform earn on this booking?

    `source` is set by which API the booking came through, not by anything the
    caller can assert: the venue admin panel always writes `counter`, the public
    site always writes `online`. So this is the venue's own trade versus trade
    the platform sent them.
    """
    return booking.source == Source.ONLINE


def commission_for(booking):
    """The amount owed on one booking, at the venue's current rate."""
    if not is_commissionable(booking) or booking.price is None:
        return Decimal("0.00"), Decimal("0.00")
    rate = booking.court.venue.commission_percent
    return money(booking.price * rate / Decimal(100)), rate


def record_booking_commission(booking):
    """Called once, when a booking is created.

    Returns the entry, or None when nothing is owed. Safe to call for every
    booking; it decides for itself.
    """
    amount, rate = commission_for(booking)
    if amount <= 0:
        return None

    entry, _ = CommissionEntry.objects.get_or_create(
        booking=booking,
        reason=EntryReason.BOOKING,
        defaults={
            "venue": booking.court.venue,
            "basis_amount": booking.price,
            "rate_percent": rate,
            "amount": amount,
        },
    )
    return entry


def reverse_booking_commission(booking, note="Booking cancelled"):
    """Credit back commission when a booking is cancelled.

    A reversing entry rather than a delete, so the ledger still shows that
    commission was charged and then returned.
    """
    charged = CommissionEntry.objects.filter(
        booking=booking, reason=EntryReason.BOOKING
    ).first()
    if not charged:
        return None

    already_reversed = CommissionEntry.objects.filter(
        booking=booking, reason=EntryReason.REVERSAL
    ).exists()
    if already_reversed:
        return None

    return CommissionEntry.objects.create(
        venue=charged.venue,
        booking=booking,
        reason=EntryReason.REVERSAL,
        basis_amount=charged.basis_amount,
        rate_percent=charged.rate_percent,
        amount=-charged.amount,
        note=note,
    )


def outstanding_for(venue):
    """What this venue owes right now: everything not yet on a settlement."""
    from django.db.models import Sum

    total = CommissionEntry.objects.filter(venue=venue, settlement__isnull=True).aggregate(
        t=Sum("amount")
    )["t"]
    return total or Decimal("0.00")
