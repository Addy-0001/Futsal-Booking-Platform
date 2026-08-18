from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Perm
from apps.accounts.permissions import HasVenuePermission, IsPlatformAdmin
from apps.venues.models import Venue

from .services import dashboard, platform_overview


def _days(request, default=30):
    """Clamped: an unbounded window would let anyone scan the whole table."""
    try:
        days = int(request.query_params.get("days", default))
    except (TypeError, ValueError):
        return default
    return max(7, min(days, 365))


class VenueAnalyticsView(APIView):
    """One venue's dashboard. Everything is derived at read time from bookings,
    payments and reviews, so it can never disagree with the ledger."""

    permission_classes = [HasVenuePermission]
    required_permission = Perm.ANALYTICS_VIEW

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def get(self, request, venue_id):
        venue = get_object_or_404(Venue, pk=venue_id)
        return Response(dashboard(venue, _days(request)))


class PlatformAnalyticsView(APIView):
    """Every venue side by side, for the platform panel."""

    permission_classes = [IsPlatformAdmin]

    def get(self, request):
        return Response(
            {"days": _days(request), "venues": platform_overview(_days(request))}
        )
