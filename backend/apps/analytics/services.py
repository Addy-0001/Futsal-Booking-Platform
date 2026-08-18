"""Reporting over data other features already record.

No models here on purpose. Every number is derived from bookings, payments and
reviews at read time, so a report can never drift from the ledger it describes.
The cost is query time; at one venue's volume that is nothing, and the honesty
is worth more than the milliseconds.
"""

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, F, Max, Sum
from django.utils import timezone

from apps.addons.models import BookingAddOn
from apps.bookings.models import BLOCKING_STATUSES, Booking, Source
from apps.bookings.models import Status as BookingStatus
from apps.pricing.payments import Payment

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _window(days):
    end = timezone.now()
    return end - timedelta(days=days), end


def _bookings(venue, since, until):
    """Games that actually held the pitch. Cancellations are counted separately."""
    return Booking.objects.filter(
        court__venue=venue,
        start_at__gte=since,
        start_at__lt=until,
        status__in=BLOCKING_STATUSES,
    )


def headline(venue, days=30):
    """The five numbers a venue owner checks first."""
    since, until = _window(days)
    played = _bookings(venue, since, until)

    court_value = played.aggregate(t=Sum("price"))["t"] or Decimal("0.00")
    extras = BookingAddOn.objects.filter(booking__in=played).aggregate(
        t=Sum(F("quantity") * F("unit_price"))
    )["t"] or Decimal("0.00")
    collected = Payment.objects.filter(booking__in=played).aggregate(
        t=Sum("amount")
    )["t"] or Decimal("0.00")

    cancelled = Booking.objects.filter(
        court__venue=venue,
        start_at__gte=since,
        start_at__lt=until,
        status=BookingStatus.CANCELLED,
    ).count()
    no_shows = Booking.objects.filter(
        court__venue=venue,
        start_at__gte=since,
        start_at__lt=until,
        status=BookingStatus.NO_SHOW,
    ).count()

    total_with_cancelled = played.count() + cancelled
    return {
        "days": days,
        "bookings": played.count(),
        "cancelled": cancelled,
        "no_shows": no_shows,
        # The rate a venue actually feels: how often a held slot fell through.
        "cancellation_rate": (
            round(cancelled * 100 / total_with_cancelled, 1) if total_with_cancelled else 0
        ),
        "court_value": court_value,
        "addons_value": extras,
        "booked_value": court_value + extras,
        "collected": collected,
        "outstanding": max(court_value + extras - collected, Decimal("0.00")),
        "online_share": _online_share(played),
    }


def _online_share(played):
    """How much of this venue's trade the platform is sending it."""
    total = played.count()
    if not total:
        return 0
    online = played.filter(source=Source.ONLINE).count()
    return round(online * 100 / total, 1)


def peak_times(venue, days=90):
    """A weekday-by-hour grid of how often each slot was booked.

    The thing a venue actually wants: which hours to price up, and which to
    discount or close.
    """
    since, until = _window(days)
    grid = defaultdict(int)
    hours = set()

    for start in _bookings(venue, since, until).values_list("start_at", flat=True):
        local = timezone.localtime(start)
        grid[(local.weekday(), local.hour)] += 1
        hours.add(local.hour)

    if not hours:
        return {"hours": [], "rows": [], "busiest": None}

    span = list(range(min(hours), max(hours) + 1))
    rows = [
        {
            "weekday": index,
            "name": name,
            "counts": [grid[(index, hour)] for hour in span],
            "total": sum(grid[(index, hour)] for hour in span),
        }
        for index, name in enumerate(WEEKDAYS)
    ]
    peak = max(grid.items(), key=lambda kv: kv[1])
    return {
        "hours": span,
        "rows": rows,
        "busiest": {
            "weekday": WEEKDAYS[peak[0][0]],
            "hour": peak[0][1],
            "bookings": peak[1],
        },
    }


def revenue_trend(venue, weeks=12):
    """Booked value week by week, oldest first, so a trend is visible."""
    end = timezone.localdate()
    # Start on the Monday of the earliest week, so buckets are whole weeks.
    first_monday = end - timedelta(days=end.weekday() + 7 * (weeks - 1))

    buckets = []
    for index in range(weeks):
        monday = first_monday + timedelta(weeks=index)
        since = timezone.make_aware(
            timezone.datetime.combine(monday, timezone.datetime.min.time()),
            timezone.get_current_timezone(),
        )
        until = since + timedelta(days=7)
        played = _bookings(venue, since, until)
        court_value = played.aggregate(t=Sum("price"))["t"] or Decimal("0.00")
        extras = BookingAddOn.objects.filter(booking__in=played).aggregate(
            t=Sum(F("quantity") * F("unit_price"))
        )["t"] or Decimal("0.00")
        buckets.append(
            {
                "week_of": monday.isoformat(),
                "bookings": played.count(),
                "value": court_value + extras,
            }
        )
    return buckets


def loyal_players(venue, days=180, limit=10):
    """Who comes back. Named players only; walk-ins have nobody to thank."""
    since, until = _window(days)
    rows = (
        _bookings(venue, since, until)
        .filter(user__isnull=False)
        .values("user_id", "user__full_name", "user__phone")
        .annotate(bookings=Count("id"), spend=Sum("price"), last_played=Max("start_at"))
        .order_by("-bookings", "-spend")[:limit]
    )
    return [
        {
            "user": r["user_id"],
            "name": r["user__full_name"] or r["user__phone"],
            "phone": r["user__phone"],
            "bookings": r["bookings"],
            "spend": r["spend"] or Decimal("0.00"),
            "last_played": r["last_played"],
        }
        for r in rows
    ]


def court_usage(venue, days=90):
    """Which courts earn their keep."""
    since, until = _window(days)
    rows = (
        _bookings(venue, since, until)
        .values("court_id", "court__name")
        .annotate(bookings=Count("id"), value=Sum("price"))
        .order_by("-bookings")
    )
    return [
        {
            "court": r["court_id"],
            "name": r["court__name"],
            "bookings": r["bookings"],
            "value": r["value"] or Decimal("0.00"),
        }
        for r in rows
    ]


def ratings(venue):
    from apps.reviews.models import venue_rating

    return venue_rating(venue)


def dashboard(venue, days=30):
    """Everything the venue dashboard needs, in one call."""
    return {
        "headline": headline(venue, days),
        "peak": peak_times(venue),
        "trend": revenue_trend(venue),
        "loyal": loyal_players(venue),
        "courts": court_usage(venue),
        "rating": ratings(venue),
    }


def platform_overview(days=30):
    """The same shape, across every venue, for the platform panel."""
    from apps.venues.models import Venue

    rows = []
    for venue in Venue.objects.filter(is_active=True).order_by("name"):
        stats = headline(venue, days)
        rows.append(
            {
                "venue": venue.id,
                "venue_name": venue.name,
                "bookings": stats["bookings"],
                "booked_value": stats["booked_value"],
                "collected": stats["collected"],
                "cancellation_rate": stats["cancellation_rate"],
                "online_share": stats["online_share"],
                "rating": ratings(venue)["average"],
            }
        )
    return rows
