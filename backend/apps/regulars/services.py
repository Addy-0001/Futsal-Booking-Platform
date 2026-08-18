"""Turning a standing arrangement into real court time.

A regular holds no time by itself. Every week is an ordinary Booking, created a
few weeks ahead and topped back up nightly, so the F02 conflict engine stays the
only authority on whether a pitch is free and a regular gets no privilege over
the player who booked first.
"""

from datetime import datetime, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.bookings.models import Source
from apps.bookings.services import create_booking, validate_window
from apps.notifications.models import Event
from apps.notifications.services import notify_regular

from .models import RegularBooking, RegularStatus, RegularWeek

# How far ahead the pitch is actually held. Far enough that a regular is visibly
# theirs, short enough that a year of empty Wednesdays never clogs the schedule.
HORIZON_WEEKS = 8


def week_window(regular, on_date):
    """The aware start and end datetimes for one week of a regular."""
    tz = timezone.get_current_timezone()
    return (
        timezone.make_aware(datetime.combine(on_date, regular.start_time), tz),
        timezone.make_aware(datetime.combine(on_date, regular.end_time), tz),
    )


def upcoming_dates(regular, weeks=HORIZON_WEEKS, from_date=None):
    """The next `weeks` dates this regular falls on, starting today at the earliest."""
    start = max(from_date or timezone.localdate(), regular.starts_on)
    first = start + timedelta(days=(regular.weekday - start.weekday()) % 7)
    return [first + timedelta(weeks=i) for i in range(weeks)]


def check_slot(regular):
    """Validate the arrangement itself: opening hours, block length, court state.

    Run against the first upcoming date, because everything it checks is the same
    every week. Availability is not checked here: a single taken week is a skipped
    week, not a reason to refuse the arrangement.
    """
    on_date = upcoming_dates(regular, weeks=1)[0]
    start, end = week_window(regular, on_date)
    validate_window(regular.court, start, end, allow_past=True)


@transaction.atomic
def extend(regular, weeks=HORIZON_WEEKS):
    """Book any week inside the horizon that is not booked yet.

    A week the conflict engine refuses is recorded as skipped rather than
    retried. Once a player has been told there is no pitch on the 14th, quietly
    giving it back later is worse than leaving the venue to arrange it.
    """
    if regular.status != RegularStatus.ACTIVE:
        return 0, 0

    known = set(regular.weeks.values_list("on_date", flat=True))
    booked = skipped = 0

    for on_date in upcoming_dates(regular, weeks):
        if on_date in known:
            continue
        start, end = week_window(regular, on_date)
        # Today's slot may already have kicked off. Nothing to hold.
        if start <= timezone.now():
            continue

        try:
            booking = create_booking(
                regular.court,
                start,
                end,
                user=regular.user,
                created_by=regular.decided_by,
                price_override=regular.rate,
                # Eight weeks at once would otherwise be eight texts.
                send_confirmation=False,
                guest_name=regular.guest_name,
                guest_phone=regular.guest_phone,
                # The platform sent this business, so every week earns commission.
                source=Source.ONLINE,
                notes=f"Regular: {regular.get_weekday_display()}s",
            )
        except ValidationError as e:
            week = RegularWeek.objects.create(
                regular=regular, on_date=on_date, skipped_reason=_reason(e)
            )
            notify_regular(
                regular,
                Event.REGULAR_WEEK_SKIPPED,
                date=f"{on_date:%d %b}",
                reason=week.skipped_reason,
            )
            skipped += 1
        else:
            RegularWeek.objects.create(regular=regular, on_date=on_date, booking=booking)
            booked += 1

    return booked, skipped


def _reason(error):
    """The first readable line out of a ValidationError."""
    if hasattr(error, "message_dict"):
        for messages in error.message_dict.values():
            if messages:
                return messages[0][:200]
    return (error.messages[0] if error.messages else "Unavailable")[:200]


def future_weeks(regular):
    """Weeks not yet played, which are the ones still worth cancelling."""
    return regular.weeks.filter(on_date__gte=timezone.localdate())


@transaction.atomic
def approve(regular, *, by=None, rate=None):
    """Accept the arrangement and hold the first stretch of weeks."""
    if regular.status == RegularStatus.ACTIVE:
        raise ValidationError({"status": "This regular is already running."})

    check_slot(regular)

    regular.status = RegularStatus.ACTIVE
    regular.rate = rate if rate is not None else regular.rate
    regular.decided_by = by
    regular.decided_at = timezone.now()
    regular.save(update_fields=["status", "rate", "decided_by", "decided_at"])

    booked, skipped = extend(regular)
    notify_regular(regular, Event.REGULAR_APPROVED)
    return booked, skipped


@transaction.atomic
def reject(regular, *, by=None, reason=""):
    if regular.status == RegularStatus.ACTIVE:
        raise ValidationError({"status": "End a running regular rather than declining it."})

    regular.status = RegularStatus.REJECTED
    regular.decision_note = reason
    regular.decided_by = by
    regular.decided_at = timezone.now()
    regular.save(update_fields=["status", "decision_note", "decided_by", "decided_at"])

    notify_regular(regular, Event.REGULAR_REJECTED, reason=reason)
    return regular


@transaction.atomic
def end(regular, *, by=None, reason=""):
    """Stop the arrangement and give back every week not yet played.

    The weeks are cancelled quietly: the player gets one message about the
    regular ending rather than one for each freed slot.
    """
    if regular.status not in (RegularStatus.ACTIVE, RegularStatus.PENDING):
        raise ValidationError({"status": "This regular is not running."})

    released = 0
    for week in future_weeks(regular).select_related("booking"):
        if week.booking_id and week.booking.is_blocking:
            week.booking.cancel(notify=False)
            released += 1
    # Drop the future rows so the same slot can be arranged again from scratch.
    future_weeks(regular).delete()

    regular.status = RegularStatus.ENDED
    regular.decision_note = reason or regular.decision_note
    regular.decided_by = by or regular.decided_by
    regular.decided_at = timezone.now()
    regular.save(update_fields=["status", "decision_note", "decided_by", "decided_at"])

    notify_regular(regular, Event.REGULAR_ENDED, reason=reason)
    return released


def request_regular(*, court, weekday, start_time, end_time, user=None, starts_on=None,
                    message="", guest_name="", guest_phone="", created_by=None):
    """Ask a venue for a standing slot. Lands pending until they decide."""
    regular = RegularBooking(
        court=court,
        user=user,
        guest_name=guest_name,
        guest_phone=guest_phone,
        weekday=weekday,
        start_time=start_time,
        end_time=end_time,
        starts_on=starts_on or timezone.localdate(),
        message=message,
        created_by=created_by or user,
    )
    regular.full_clean(exclude=["decided_by", "created_by", "user"])
    check_slot(regular)
    regular.save()

    notify_regular(regular, Event.REGULAR_REQUESTED)
    return regular


def extend_all():
    """Top every live regular back up to the horizon. Run nightly."""
    booked = skipped = 0
    for regular in RegularBooking.objects.filter(
        status=RegularStatus.ACTIVE, court__is_active=True, court__venue__is_active=True
    ).select_related("court__venue", "user"):
        b, s = extend(regular)
        booked += b
        skipped += s
    return booked, skipped


def occupied_weekday_slots(court, weekday):
    """Times on this weekday already held by a live regular at this court's family.

    Used to warn a player before they ask for a slot somebody else has standing.
    """
    return RegularBooking.objects.filter(
        court_id__in=court.family_ids(), weekday=weekday, status=RegularStatus.ACTIVE
    ).values_list("start_time", "end_time")
