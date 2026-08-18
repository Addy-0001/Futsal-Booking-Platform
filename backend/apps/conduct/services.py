"""Deciding whether a number may book, and counting no-shows.

One function, `check`, called from the booking path. Everything else here feeds
it or reports on it.
"""

from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from .models import ConductRecord, Severity

# How many no-shows before the venue is told to consider acting.
NO_SHOW_THRESHOLD = 3


class Blacklisted(ValidationError):
    """Raised instead of silently letting a banned number book."""


def active_records(phone, venue=None):
    """Live records that apply to this number here: this venue's, plus the
    platform's, which apply everywhere."""
    if not phone:
        return ConductRecord.objects.none()

    scope = Q(venue__isnull=True)
    if venue is not None:
        scope |= Q(venue=venue)

    return (
        ConductRecord.objects.filter(scope, phone=phone, lifted_at__isnull=True)
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))
        .select_related("venue")
    )


def check(phone, venue):
    """Raise if this number is banned from this venue. Flags never block."""
    ban = active_records(phone, venue).filter(severity=Severity.BAN).first()
    if not ban:
        return None

    where = "Booksal" if ban.venue_id is None else ban.venue.name
    detail = f"This number cannot book at {where}."
    if ban.expires_at:
        detail += f" The restriction lifts on {timezone.localtime(ban.expires_at):%d %b}."
    raise Blacklisted({"detail": detail})


def flags_for(phone, venue):
    """What staff should see about this number, without blocking anything."""
    return [
        {
            "id": r.id,
            "severity": r.severity,
            "reason": r.get_reason_display(),
            "note": r.note,
            "scope": r.scope,
            "expires_at": r.expires_at,
        }
        for r in active_records(phone, venue)
    ]


def lift(record, by=None):
    record.lifted_at = timezone.now()
    record.lifted_by = by
    record.save(update_fields=["lifted_at", "lifted_by"])
    return record


def no_show_counts(venue, threshold=NO_SHOW_THRESHOLD):
    """Numbers that keep not turning up, worst first.

    A venue asked to "flag bad players" needs the evidence in front of it, not a
    box to type a number into from memory.
    """
    from django.db.models import Count, Max

    from apps.bookings.models import Booking
    from apps.bookings.models import Status as BookingStatus

    rows = (
        Booking.objects.filter(court__venue=venue, status=BookingStatus.NO_SHOW)
        .values("user__phone", "guest_phone", "user__full_name", "guest_name")
        .annotate(count=Count("id"), last=Max("start_at"))
        .order_by("-count")
    )

    tally = {}
    for row in rows:
        phone = row["user__phone"] or row["guest_phone"]
        if not phone:
            continue
        entry = tally.setdefault(
            phone,
            {
                "phone": phone,
                "name": row["user__full_name"] or row["guest_name"] or "",
                "no_shows": 0,
                "last": row["last"],
            },
        )
        entry["no_shows"] += row["count"]
        entry["last"] = max(entry["last"], row["last"])

    known = set(
        active_records_phones(venue)
    )
    return [
        {**e, "already_flagged": e["phone"] in known}
        for e in sorted(tally.values(), key=lambda e: -e["no_shows"])
        if e["no_shows"] >= threshold
    ]


def active_records_phones(venue):
    return (
        ConductRecord.objects.filter(
            Q(venue=venue) | Q(venue__isnull=True), lifted_at__isnull=True
        )
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))
        .values_list("phone", flat=True)
    )
