"""Joining a queue, and telling everyone the moment a slot frees up.

Nobody gets an exclusive hold. When a booking is cancelled every open entry for
that window is told at once and the first to book wins, which fills the slot
fastest and needs no timers or claim state.
"""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.bookings.services import is_free, validate_window
from apps.notifications.models import Event
from apps.notifications.services import queue as queue_notification

from .models import OPEN_STATUSES, WaitlistEntry, WaitStatus


def _context(entry):
    local = timezone.localtime(entry.start_at)
    return {
        "name": entry.user.full_name or "there",
        "venue": entry.court.venue.name,
        "court": entry.court.name,
        "date": f"{local:%d %b}",
        "time": f"{local:%H:%M}",
    }


def _tell(entry, event):
    venue = entry.court.venue
    if not venue.notifications_enabled:
        return None
    return queue_notification(
        event,
        phone=entry.user.phone,
        context=_context(entry),
        recipient=entry.user,
        venue=venue,
    )


def open_entries_for(court, start, end):
    """Open entries whose window overlaps this one, anywhere in the court family.

    Family, not just the court: cancelling the 7-a-side frees the halves under
    it, and the people waiting on a half want to know.
    """
    return (
        WaitlistEntry.objects.filter(
            court_id__in=court.family_ids(),
            status__in=OPEN_STATUSES,
            start_at__lt=end,
            end_at__gt=start,
        )
        .select_related("court__venue", "user")
        .order_by("created_at")
    )


@transaction.atomic
def join(court, start, end, user):
    """Ask to be told when this slot frees up."""
    validate_window(court, start, end)

    if is_free(court, start, end):
        raise ValidationError(
            {"detail": "That slot is free right now. Book it instead of queueing."}
        )

    existing = WaitlistEntry.objects.filter(
        court=court, user=user, start_at=start
    ).first()
    if existing:
        if existing.is_open:
            raise ValidationError({"detail": "You are already on the list for that slot."})
        # A slot they queued for before and lost. Let them try again.
        existing.status = WaitStatus.WAITING
        existing.notified_at = None
        existing.closed_at = None
        existing.end_at = end
        existing.save(update_fields=["status", "notified_at", "closed_at", "end_at"])
        _tell(existing, Event.WAITLIST_JOINED)
        return existing

    entry = WaitlistEntry(court=court, user=user, start_at=start, end_at=end)
    entry.full_clean(exclude=["user", "court"])
    entry.save()
    _tell(entry, Event.WAITLIST_JOINED)
    return entry


def leave(entry):
    entry.status = WaitStatus.LEFT
    entry.closed_at = timezone.now()
    entry.save(update_fields=["status", "closed_at"])
    return entry


@transaction.atomic
def slot_freed(court, start, end):
    """Tell everyone waiting on this window. Returns how many were told.

    Checks the slot is genuinely free first: cancelling one booking may still
    leave another, or a block, in the way, and a false alarm is worse than
    silence.
    """
    if not is_free(court, start, end):
        return 0

    told = 0
    now = timezone.now()
    for entry in open_entries_for(court, start, end):
        # No point telling someone about a slot that has already started.
        if entry.start_at <= now:
            continue
        entry.status = WaitStatus.NOTIFIED
        entry.notified_at = now
        entry.save(update_fields=["status", "notified_at"])
        _tell(entry, Event.WAITLIST_SLOT_FREE)
        told += 1
    return told


def close_for_booking(booking):
    """Whoever just booked is off the list, for their own slot.

    Called after any booking is created, so a player who queued and then won the
    race is not left with a stale entry.
    """
    if not booking.user_id:
        return 0
    return WaitlistEntry.objects.filter(
        court_id__in=booking.court.family_ids(),
        user_id=booking.user_id,
        status__in=OPEN_STATUSES,
        start_at__lt=booking.end_at,
        end_at__gt=booking.start_at,
    ).update(status=WaitStatus.BOOKED, closed_at=timezone.now())


def expire_past():
    """Close entries for slots that have started. Run on a schedule."""
    return WaitlistEntry.objects.filter(
        status__in=OPEN_STATUSES, start_at__lte=timezone.now()
    ).update(status=WaitStatus.EXPIRED, closed_at=timezone.now())


def demand_for(venue, limit=10):
    """The slots most people are waiting on. A venue's clearest demand signal."""
    from django.db.models import Count

    return (
        WaitlistEntry.objects.filter(
            court__venue=venue, status__in=OPEN_STATUSES, start_at__gt=timezone.now()
        )
        .values("court_id", "court__name", "start_at", "end_at")
        .annotate(waiting=Count("id"))
        .order_by("-waiting", "start_at")[:limit]
    )
