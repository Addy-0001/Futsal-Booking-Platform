from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import Perm
from apps.accounts.permissions import HasVenuePermission, IsPlatformAdmin
from apps.platformops.services import record
from apps.venues.models import Court

from .models import RegularBooking, RegularStatus
from .serializers import (
    DecisionSerializer,
    PublicRegularSerializer,
    RegularDetailSerializer,
    RegularSerializer,
    RequestSerializer,
)
# Aliased: the viewset actions share these names, and a reader should not have
# to work out which one a call resolves to.
from .services import (
    approve as approve_regular,
    end as end_regular,
    extend,
    reject as reject_regular,
    request_regular,
)


def as_400(error):
    return Response(
        error.message_dict if hasattr(error, "message_dict") else {"detail": error.messages},
        status=status.HTTP_400_BAD_REQUEST,
    )


class MyRegularViewSet(viewsets.ReadOnlyModelViewSet):
    """A player's own standing slots, and asking for a new one."""

    permission_classes = [IsAuthenticated]
    serializer_class = PublicRegularSerializer

    def get_queryset(self):
        return (
            RegularBooking.objects.filter(user=self.request.user)
            .select_related("court__venue")
            .prefetch_related("weeks__booking")
        )

    def create(self, request):
        s = RequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = dict(s.validated_data)
        court = get_object_or_404(Court, pk=data.pop("court"), is_active=True)

        if self.get_queryset().filter(
            court=court,
            weekday=data["weekday"],
            start_time=data["start_time"],
            status__in=(RegularStatus.PENDING, RegularStatus.ACTIVE),
        ).exists():
            return Response(
                {"detail": "You have already asked for that slot."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            regular = request_regular(court=court, user=request.user, **data)
        except DjangoValidationError as e:
            return as_400(e)
        return Response(
            PublicRegularSerializer(regular).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """A player giving up their own regular. Frees every week not yet played."""
        regular = self.get_object()
        try:
            released = end_regular(regular, by=request.user, reason="Cancelled by the player.")
        except DjangoValidationError as e:
            return as_400(e)
        return Response({"released": released, "regular": PublicRegularSerializer(regular).data})


class VenueRegularViewSet(viewsets.ModelViewSet):
    """Requests and running regulars, from the venue admin panel."""

    permission_classes = [HasVenuePermission]
    required_permission = Perm.REGULAR_MANAGE
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def get_queryset(self):
        qs = (
            RegularBooking.objects.filter(court__venue_id=self.kwargs["venue_id"])
            .select_related("court__venue", "user")
            .prefetch_related("weeks__booking")
        )
        if state := self.request.query_params.get("status"):
            qs = qs.filter(status=state)
        if court := self.request.query_params.get("court"):
            qs = qs.filter(court_id=court)
        return qs

    def get_serializer_class(self):
        return RegularDetailSerializer if self.action == "retrieve" else RegularSerializer

    def perform_create(self, serializer):
        """A regular the venue arranged at the counter. Live straight away."""
        court = get_object_or_404(
            Court, pk=self.request.data.get("court"), venue_id=self.kwargs["venue_id"]
        )
        regular = serializer.save(court=court, created_by=self.request.user)
        approve_regular(regular, by=self.request.user, rate=regular.rate)

    def perform_destroy(self, instance):
        # Deleting would strand the bookings it is holding. End it instead.
        end_regular(instance, by=self.request.user, reason="Removed by the venue.")

    def _decision(self, request, run):
        regular = self.get_object()
        s = DecisionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            result = run(regular, s.validated_data)
        except DjangoValidationError as e:
            return as_400(e)
        regular.refresh_from_db()
        return Response({**result, "regular": RegularDetailSerializer(regular).data})

    @action(detail=True, methods=["post"])
    def approve(self, request, venue_id=None, pk=None):
        """Accept and hold the first stretch of weeks, at a negotiated rate if set."""

        def run(regular, data):
            booked, skipped = approve_regular(regular, by=request.user, rate=data.get("rate"))
            return {"booked": booked, "skipped": skipped}

        return self._decision(request, run)

    @action(detail=True, methods=["post"])
    def reject(self, request, venue_id=None, pk=None):
        def run(regular, data):
            reject_regular(regular, by=request.user, reason=data.get("reason", ""))
            return {}

        return self._decision(request, run)

    @action(detail=True, methods=["post"])
    def end(self, request, venue_id=None, pk=None):
        def run(regular, data):
            return {"released": end_regular(regular, by=request.user, reason=data.get("reason", ""))}

        return self._decision(request, run)

    @action(detail=True, methods=["post"], url_path="top-up")
    def top_up(self, request, venue_id=None, pk=None):
        """Book any missing week now rather than waiting for tonight's run."""
        regular = self.get_object()
        booked, skipped = extend(regular)
        regular.refresh_from_db()
        return Response(
            {
                "booked": booked,
                "skipped": skipped,
                "regular": RegularDetailSerializer(regular).data,
            }
        )


class PlatformRegularViewSet(viewsets.ModelViewSet):
    """Every regular on the platform, with the same powers a venue has.

    The platform panel is the only administrative surface, so an operator has to
    be able to settle a dispute without borrowing a venue login.
    """

    permission_classes = [IsPlatformAdmin]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        qs = (
            RegularBooking.objects.select_related("court__venue", "user", "decided_by")
            .prefetch_related("weeks__booking")
            .order_by("-created_at")
        )
        params = self.request.query_params
        if state := params.get("status"):
            qs = qs.filter(status=state)
        if venue := params.get("venue"):
            qs = qs.filter(court__venue_id=venue)
        return qs

    def get_serializer_class(self):
        return RegularDetailSerializer if self.action == "retrieve" else RegularSerializer

    def perform_destroy(self, instance):
        record(self.request, "regular.end", instance, venue=instance.venue)
        end_regular(instance, by=self.request.user, reason="Ended by the platform.")

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        regular = self.get_object()
        s = DecisionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            booked, skipped = approve_regular(
                regular, by=request.user, rate=s.validated_data.get("rate")
            )
        except DjangoValidationError as e:
            return as_400(e)
        record(request, "regular.approve", regular, venue=regular.venue)
        regular.refresh_from_db()
        return Response(
            {
                "booked": booked,
                "skipped": skipped,
                "regular": RegularDetailSerializer(regular).data,
            }
        )

    @action(detail=True, methods=["post"])
    def end(self, request, pk=None):
        regular = self.get_object()
        try:
            released = end_regular(regular, by=request.user, reason=request.data.get("reason", ""))
        except DjangoValidationError as e:
            return as_400(e)
        record(request, "regular.end", regular, venue=regular.venue)
        regular.refresh_from_db()
        return Response(
            {"released": released, "regular": RegularDetailSerializer(regular).data}
        )
