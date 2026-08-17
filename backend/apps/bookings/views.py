from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import Perm
from apps.accounts.permissions import HasVenuePermission
from apps.venues.models import Venue
from apps.venues.views import parse_date

from .models import BlockedSlot, Booking, Status
from .serializers import (
    BlockedSlotSerializer,
    BookingCreateSerializer,
    BookingSerializer,
    BookingStatusSerializer,
)


class MyBookingViewSet(viewsets.ModelViewSet):
    """A player's own bookings."""

    permission_classes = [IsAuthenticated]
    serializer_class = BookingSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = Booking.objects.filter(user=self.request.user).select_related(
            "court__venue", "court__sport"
        )
        when = self.request.query_params.get("when")
        if when == "upcoming":
            qs = qs.filter(end_at__gte=timezone.now()).exclude(status=Status.CANCELLED)
        elif when == "past":
            qs = qs.filter(end_at__lt=timezone.now())
        return qs.order_by("-start_at")

    def create(self, request):
        s = BookingCreateSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        booking = s.save()
        return Response(BookingSerializer(booking).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        booking = get_object_or_404(Booking, pk=pk, user=request.user)
        if booking.status == Status.CANCELLED:
            return Response(BookingSerializer(booking).data)
        if booking.start_at <= timezone.now():
            return Response(
                {"detail": "This booking has already started. Call the venue to change it."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        booking.cancel()
        return Response(BookingSerializer(booking).data)


class VenueBookingViewSet(viewsets.ModelViewSet):
    """Bookings for one venue, from the admin panel."""

    permission_classes = [HasVenuePermission]
    serializer_class = BookingSerializer
    required_permission = Perm.BOOKING_VIEW
    http_method_names = ["get", "post", "head", "options"]

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def get_permissions(self):
        # Reading is the baseline; writing needs its own grant.
        if self.action == "create":
            self.required_permission = Perm.BOOKING_CREATE
        elif self.action in ("cancel", "set_status"):
            self.required_permission = Perm.BOOKING_CANCEL
        else:
            self.required_permission = Perm.BOOKING_VIEW
        return super().get_permissions()

    def get_queryset(self):
        qs = Booking.objects.filter(court__venue_id=self.kwargs["venue_id"]).select_related(
            "court", "court__venue", "court__sport", "user"
        )
        if on := self.request.query_params.get("date"):
            day = parse_date(on)
            if day:
                qs = qs.filter(start_at__date=day)
        if court := self.request.query_params.get("court"):
            qs = qs.filter(court_id=court)
        if self.request.query_params.get("include_cancelled") != "true":
            qs = qs.exclude(status=Status.CANCELLED)
        return qs.order_by("start_at")

    def create(self, request, venue_id=None):
        s = BookingCreateSerializer(
            data=request.data, context={"request": request}, as_staff=True
        )
        s.is_valid(raise_exception=True)
        court = s.validated_data["court"]
        if str(court.venue_id) != str(venue_id):
            return Response(
                {"court": ["That court belongs to a different venue."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(BookingSerializer(s.save()).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None, venue_id=None):
        booking = get_object_or_404(self.get_queryset(), pk=pk)
        booking.cancel()
        return Response(BookingSerializer(booking).data)

    @action(detail=True, methods=["post"], url_path="status")
    def set_status(self, request, pk=None, venue_id=None):
        booking = get_object_or_404(self.get_queryset(), pk=pk)
        s = BookingStatusSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        booking.status = s.validated_data["status"]
        booking.save(update_fields=["status"])
        return Response(BookingSerializer(booking).data)


class VenueBlockViewSet(viewsets.ModelViewSet):
    """Time the venue takes off the market. Requires `slot.manage`."""

    permission_classes = [HasVenuePermission]
    serializer_class = BlockedSlotSerializer
    required_permission = Perm.SLOT_MANAGE

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def get_queryset(self):
        qs = BlockedSlot.objects.filter(court__venue_id=self.kwargs["venue_id"]).select_related(
            "court"
        )
        if on := self.request.query_params.get("date"):
            day = parse_date(on)
            if day:
                qs = qs.filter(start_at__date=day)
        return qs

    def perform_create(self, serializer):
        venue = get_object_or_404(Venue, pk=self.kwargs["venue_id"])
        if serializer.validated_data["court"].venue_id != venue.id:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"court": "That court belongs to a different venue."})
        serializer.save(created_by=self.request.user)
