from datetime import date

from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Perm
from apps.accounts.permissions import HasVenuePermission, IsPlatformAdmin
from apps.bookings.models import Status
from apps.bookings.serializers import SlotSerializer
from apps.bookings.services import day_slots
from apps.pricing.services import day_prices, holiday_dates, rules_for

from .models import Court, Sport, Venue
from .serializers import (
    CourtSerializer,
    CourtWriteSerializer,
    SportSerializer,
    VenueDetailSerializer,
    VenueListSerializer,
)


def parse_date(raw):
    if not raw:
        return date.today()
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


class SportListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(SportSerializer(Sport.objects.filter(is_active=True), many=True).data)


class VenueViewSet(viewsets.ReadOnlyModelViewSet):
    """Public browsing. Read-only, no auth."""

    permission_classes = [AllowAny]
    lookup_field = "slug"

    def get_queryset(self):
        qs = Venue.objects.filter(is_active=True).prefetch_related(
            Prefetch("courts", queryset=Court.objects.filter(is_active=True).select_related("sport")),
            "hours",
        )
        params = self.request.query_params
        if city := params.get("city"):
            qs = qs.filter(city__iexact=city)
        if sport := params.get("sport"):
            qs = qs.filter(courts__sport__slug=sport, courts__is_active=True).distinct()
        if q := params.get("q"):
            qs = qs.filter(name__icontains=q)
        return qs

    def get_serializer_class(self):
        return VenueDetailSerializer if self.action == "retrieve" else VenueListSerializer

    @action(detail=True, methods=["get"])
    def availability(self, request, slug=None):
        """Slots for one venue on one day, grouped by court.

        `?date=YYYY-MM-DD`, optional `?court=<id>` and `?sport=<slug>`.
        """
        venue = self.get_object()
        on = parse_date(request.query_params.get("date"))
        if on is None:
            return Response(
                {"date": ["Use YYYY-MM-DD."]}, status=status.HTTP_400_BAD_REQUEST
            )

        courts = venue.courts.filter(is_active=True, is_bookable=True).select_related("sport")
        if court_id := request.query_params.get("court"):
            courts = courts.filter(pk=court_id)
        if sport := request.query_params.get("sport"):
            courts = courts.filter(sport__slug=sport)

        # Fetch pricing once for the whole day rather than per slot.
        rules = rules_for(venue)
        holidays = holiday_dates(venue, {on})

        return Response(
            {
                "venue": venue.slug,
                "date": on.isoformat(),
                "is_holiday": on in holidays,
                "courts": [
                    {
                        "court": CourtSerializer(c).data,
                        "slots": SlotSerializer(
                            day_prices(c, day_slots(c, on), rules, holidays), many=True
                        ).data,
                    }
                    for c in courts
                ],
            }
        )


class PlatformVenueView(APIView):
    """Every venue with its counts, for the platform panel.

    Includes inactive venues, which the public list hides.
    """

    permission_classes = [IsPlatformAdmin]

    def get(self, request):
        upcoming = Count(
            "courts__bookings",
            filter=Q(courts__bookings__start_at__gte=timezone.now())
            & ~Q(courts__bookings__status=Status.CANCELLED),
            distinct=True,
        )
        venues = (
            Venue.objects.annotate(
                court_count=Count("courts", filter=Q(courts__is_active=True), distinct=True),
                upcoming_bookings=upcoming,
                staff_count=Count("members", filter=Q(members__is_active=True), distinct=True),
            )
            .prefetch_related(
                Prefetch(
                    "courts",
                    queryset=Court.objects.filter(is_active=True).select_related("sport"),
                )
            )
            .order_by("name")
        )

        return Response(
            [
                {
                    **VenueListSerializer(v).data,
                    "is_active": v.is_active,
                    "court_count": v.court_count,
                    "staff_count": v.staff_count,
                    "upcoming_bookings": v.upcoming_bookings,
                }
                for v in venues
            ]
        )


class VenueCourtViewSet(viewsets.ModelViewSet):
    """Court management from the admin panel. Requires `court.manage` at the venue."""

    permission_classes = [HasVenuePermission]
    required_permission = Perm.COURT_MANAGE

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    @property
    def venue(self):
        return get_object_or_404(Venue, pk=self.kwargs["venue_id"])

    def get_queryset(self):
        return Court.objects.filter(venue_id=self.kwargs["venue_id"]).select_related("sport")

    def get_serializer_class(self):
        return CourtSerializer if self.request.method in ("GET", "HEAD") else CourtWriteSerializer

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "venue": self.venue}

    def perform_destroy(self, instance):
        # Courts carry booking history, so retire rather than delete.
        instance.is_active = False
        instance.save(update_fields=["is_active"])
