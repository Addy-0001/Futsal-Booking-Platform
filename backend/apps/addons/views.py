from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Perm
from apps.accounts.permissions import HasVenuePermission, IsPlatformAdmin
from apps.bookings.models import Booking, Status as BookingStatus
from apps.bookings.serializers import BookingSerializer
from apps.platformops.services import record
from apps.venues.models import Court

from .models import AddOn
from .serializers import AddOnSerializer, OrderSerializer, VenueAddOnSerializer
from .services import available_for, quote_order, set_order


def as_400(error):
    return Response(
        error.message_dict if hasattr(error, "message_dict") else {"detail": error.messages},
        status=status.HTTP_400_BAD_REQUEST,
    )


class CourtAddOnsView(APIView):
    """What can be ordered with a booking on this court. Public, so the picker
    can show the extras before anyone signs in."""

    permission_classes = []
    authentication_classes = []

    def get(self, request, court_id):
        court = get_object_or_404(
            Court, pk=court_id, is_active=True, venue__is_active=True
        )
        return Response(AddOnSerializer(available_for(court), many=True).data)


class OrderQuoteView(APIView):
    """What a basket would cost, before anything is booked."""

    permission_classes = []
    authentication_classes = []

    def post(self, request):
        court = get_object_or_404(
            Court, pk=request.data.get("court"), is_active=True, venue__is_active=True
        )
        return Response(quote_order(court, request.data.get("addons") or []))


class MyOrderView(APIView):
    """A player changing their own order after booking, up until kick-off."""

    permission_classes = [IsAuthenticated]

    def post(self, request, booking_id):
        booking = get_object_or_404(
            Booking, pk=booking_id, user=request.user, status=BookingStatus.CONFIRMED
        )
        s = OrderSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            set_order(booking, s.validated_data["addons"])
        except DjangoValidationError as e:
            return as_400(e)
        booking.refresh_from_db()
        return Response(BookingSerializer(booking).data)


class VenueAddOnViewSet(viewsets.ModelViewSet):
    """The venue's catalogue. An add-on price is a price, so this rides on
    `pricing.manage` rather than inventing a permission for it."""

    permission_classes = [HasVenuePermission]
    required_permission = Perm.PRICING_MANAGE
    serializer_class = VenueAddOnSerializer

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def get_queryset(self):
        return AddOn.objects.filter(venue_id=self.kwargs["venue_id"]).select_related(
            "sport", "venue"
        )

    def perform_create(self, serializer):
        serializer.save(venue_id=self.kwargs["venue_id"])

    def perform_destroy(self, instance):
        """Retire rather than delete once it has been sold.

        Order lines protect the catalogue row, and rewriting somebody's receipt
        to make a delete work would be worse than leaving the item listed.
        """
        if instance.lines.exists():
            instance.is_active = False
            instance.save(update_fields=["is_active"])
        else:
            instance.delete()


class VenueOrderView(APIView):
    """Adding extras at the counter, on any booking at this venue."""

    permission_classes = [HasVenuePermission]
    required_permission = Perm.BOOKING_CREATE

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def post(self, request, venue_id, booking_id):
        booking = get_object_or_404(
            Booking, pk=booking_id, court__venue_id=venue_id
        )
        s = OrderSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            # Staff may add to a game already played: somebody buys water at
            # full time and it still has to go on the bill.
            set_order(booking, s.validated_data["addons"], allow_past=True)
        except DjangoValidationError as e:
            return as_400(e)
        booking.refresh_from_db()
        return Response(BookingSerializer(booking).data)


class PlatformAddOnViewSet(viewsets.ModelViewSet):
    """Every venue's catalogue, for the platform panel.

    The platform panel is the only administrative surface, so an operator can
    fix a mispriced item on any venue without borrowing their login.
    """

    permission_classes = [IsPlatformAdmin]
    serializer_class = AddOnSerializer

    def get_queryset(self):
        qs = AddOn.objects.select_related("venue", "sport")
        params = self.request.query_params
        if venue := params.get("venue"):
            qs = qs.filter(venue_id=venue)
        if params.get("active") == "true":
            qs = qs.filter(is_active=True)
        return qs.order_by("venue__name", "sort_order", "name")

    def perform_update(self, serializer):
        before = {"price": str(serializer.instance.price), "name": serializer.instance.name}
        addon = serializer.save()
        record(
            self.request,
            "addon.update",
            addon,
            venue=addon.venue,
            before=before,
            after={"price": str(addon.price), "name": addon.name},
        )

    def perform_destroy(self, instance):
        record(self.request, "addon.delete", instance, venue=instance.venue)
        if instance.lines.exists():
            instance.is_active = False
            instance.save(update_fields=["is_active"])
        else:
            instance.delete()

    @action(detail=False, methods=["get"])
    def sales(self, request):
        """What add-ons earned, per venue. Never part of the commission base."""
        from django.db.models import F, Sum

        from .models import BookingAddOn

        rows = (
            BookingAddOn.objects.filter(
                booking__status__in=(
                    BookingStatus.CONFIRMED,
                    BookingStatus.COMPLETED,
                    BookingStatus.NO_SHOW,
                )
            )
            .values("addon__venue_id", "addon__venue__name")
            .annotate(
                units=Sum("quantity"),
                value=Sum(F("quantity") * F("unit_price")),
            )
            .order_by("-value")
        )
        return Response(
            [
                {
                    "venue": r["addon__venue_id"],
                    "venue_name": r["addon__venue__name"],
                    "units": r["units"],
                    "value": r["value"],
                }
                for r in rows
            ]
        )
