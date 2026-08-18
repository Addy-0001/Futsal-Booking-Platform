"""Availability and booking creation.

Everything that decides whether a court is free lives here, so the admin panel,
the public site, and the seed all answer the question the same way.
"""

from datetime import datetime, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.venues.models import Court

from .models import BLOCKING_STATUSES, BlockedSlot, Booking


class SlotUnavailable(ValidationError):
    """The requested time is taken. Raised instead of silently double-booking."""


def overlapping(qs, start, end):
    """Rows that overlap [start, end).

    Touching ends do not overlap: a 13:00-14:00 booking leaves 14:00-15:00 free.
    """
    return qs.filter(start_at__lt=end, end_at__gt=start)


def conflicts(court, start, end, exclude_booking_id=None):
    """Bookings and blocks that would collide with [start, end) on `court`.

    Checks the court's whole family, so booking a 5-a-side half reports the
    clash with the 7-a-side pitch above it.
    """
    family = court.family_ids()

    bookings = overlapping(
        Booking.objects.filter(court_id__in=family, status__in=BLOCKING_STATUSES), start, end
    )
    if exclude_booking_id:
        bookings = bookings.exclude(pk=exclude_booking_id)

    blocks = overlapping(BlockedSlot.objects.filter(court_id__in=family), start, end)
    return list(bookings.select_related("court")), list(blocks.select_related("court"))


def is_free(court, start, end, exclude_booking_id=None):
    b, k = conflicts(court, start, end, exclude_booking_id)
    return not b and not k


def _venue_hours(court, local_date):
    return court.venue.hours.filter(weekday=local_date.weekday()).first()


def validate_window(court, start, end, *, allow_past=False):
    """Rules that do not depend on other bookings."""
    if end <= start:
        raise ValidationError({"end_at": "End time must be after the start time."})

    if not court.is_bookable:
        raise ValidationError({"court": f"{court.name} is not available for booking."})

    if not court.is_active or not court.venue.is_active:
        raise ValidationError({"court": "This court is not currently open for bookings."})

    if not allow_past and start < timezone.now():
        raise ValidationError({"start_at": "That time has already passed."})

    minutes = (end - start).total_seconds() / 60
    step = court.booking_minutes
    if minutes % step:
        raise ValidationError(
            {"end_at": f"Bookings at this court are made in {step}-minute blocks."}
        )

    local_start = timezone.localtime(start)
    local_end = timezone.localtime(end)

    hours = _venue_hours(court, local_start.date())
    if not hours:
        raise ValidationError({"start_at": "The venue is closed on that day."})

    # A booking that runs past midnight would need the next day's hours too.
    # Venues here close before midnight, so reject rather than guess.
    if local_end.date() != local_start.date() and not (
        local_end.time() == datetime.min.time()
    ):
        raise ValidationError({"end_at": "Bookings cannot run past midnight."})

    end_time = local_end.time() if local_end.date() == local_start.date() else hours.closes_at
    if local_start.time() < hours.opens_at or end_time > hours.closes_at:
        raise ValidationError(
            {
                "start_at": f"The venue is open {hours.opens_at:%H:%M} to "
                f"{hours.closes_at:%H:%M} that day."
            }
        )


@transaction.atomic
def create_booking(
    court,
    start,
    end,
    *,
    user=None,
    created_by=None,
    allow_past=False,
    price_override=None,
    send_confirmation=True,
    **extra,
):
    """Create a booking, or raise if the slot is taken.

    Locks the root of the court's family before checking. Two people booking the
    7-a-side pitch and one of its 5-a-side halves at the same instant both wait
    on the same row, so exactly one wins.

    `price_override` fixes the price instead of quoting it, for a rate the venue
    negotiated. It is applied before the advance and the commission are worked
    out, so both follow the price actually charged.

    `send_confirmation=False` suppresses the "booked!" text. A regular booking
    rolls out eight weeks at once and should not send eight texts; the reminder
    before each game still goes out.
    """
    validate_window(court, start, end, allow_past=allow_past)

    # A banned number is refused before anything is written. Checked here rather
    # than in a view so the counter, the public site and the seed all agree.
    from apps.conduct.services import check as check_conduct

    check_conduct(
        (user.phone if user else None) or extra.get("guest_phone", ""), court.venue
    )

    # Take the lock, then re-read state under it.
    Court.objects.select_for_update().filter(pk=court.root().pk).first()

    booked, blocked = conflicts(court, start, end)
    if booked:
        other = booked[0]
        detail = (
            f"{other.court.name} is already booked for that time."
            if other.court_id != court.pk
            else "That slot is already booked."
        )
        raise SlotUnavailable({"start_at": detail})
    if blocked:
        raise SlotUnavailable({"start_at": "That time has been blocked by the venue."})

    # Price is resolved and frozen here, under the same lock, so the number a
    # player was shown is the number they are billed.
    from apps.pricing.services import advance_due, quote

    if price_override is None:
        priced = quote(court, start, end)
        amount, breakdown = priced["amount"], priced["breakdown"]
    else:
        amount = price_override
        breakdown = {"kind": "negotiated", "amount": str(price_override)}

    booking = Booking.objects.create(
        court=court,
        start_at=start,
        end_at=end,
        user=user,
        created_by=created_by,
        price=amount,
        price_breakdown=breakdown,
        advance_due=advance_due(court.venue, amount),
        **extra,
    )

    # Platform commission, if this booking was not taken at the venue's counter.
    from apps.billing.services import record_booking_commission

    record_booking_commission(booking)

    # Confirmation now, reminder scheduled before kickoff. Queued inside the
    # transaction, sent by a worker, so a slow gateway never blocks a booking.
    from apps.notifications.services import notify_booking_confirmed

    notify_booking_confirmed(booking, confirm=send_confirmation)

    # Whoever booked it no longer needs to be on the list for it.
    from apps.waitlist.services import close_for_booking

    close_for_booking(booking)

    return booking


def day_slots(court, local_date):
    """Every slot for one court on one local date, each marked free or taken.

    Drives the public picker and the admin schedule from a single definition.
    """
    hours = _venue_hours(court, local_date)
    if not hours or not court.is_bookable or not court.is_active:
        return []

    tz = timezone.get_current_timezone()
    cursor = timezone.make_aware(datetime.combine(local_date, hours.opens_at), tz)
    closes = timezone.make_aware(datetime.combine(local_date, hours.closes_at), tz)
    step = timedelta(minutes=court.booking_minutes)
    now = timezone.now()

    # Pull the day's conflicts once rather than per slot.
    family = court.family_ids()
    booked = list(
        overlapping(
            Booking.objects.filter(
                court_id__in=family, status__in=BLOCKING_STATUSES
            ).select_related("court"),
            cursor,
            closes,
        )
    )
    blocks = list(
        overlapping(BlockedSlot.objects.filter(court_id__in=family), cursor, closes)
    )

    slots = []
    while cursor + step <= closes:
        end = cursor + step
        hit = next((b for b in booked if b.start_at < end and b.end_at > cursor), None)
        block = next((b for b in blocks if b.start_at < end and b.end_at > cursor), None)

        if hit:
            reason = "booked"
        elif block:
            reason = "blocked"
        elif end <= now:
            reason = "past"
        else:
            reason = None

        slots.append(
            {
                "start_at": cursor,
                "end_at": end,
                "is_available": reason is None,
                "reason": reason,
                # Which court in the family caused it, so the admin grid can say
                # "held by the 7-a-side pitch" instead of just "unavailable".
                "held_by": (hit or block).court.name if (hit or block) else None,
                "booking_id": hit.pk if hit else None,
            }
        )
        cursor = end

    return slots
