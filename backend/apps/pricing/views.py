from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError

from django.db.models import F, Sum
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.addons.models import BookingAddOn
from apps.accounts.models import Perm
from apps.accounts.permissions import HasVenuePermission, IsPlatformAdmin
from apps.bookings.models import BLOCKING_STATUSES, Booking
from apps.venues.models import Court, Venue
from apps.venues.views import parse_date

from .models import Holiday, PriceRule
from .payments import Payment
from .serializers import (
    HolidaySerializer,
    PaymentSerializer,
    PriceRuleSerializer,
    QuerySerializer,
)
from .services import advance_due, quote
from .splits import preview as split_preview, record_split


def as_400(error):
    return Response(
        error.message_dict if hasattr(error, "message_dict") else {"detail": error.messages},
        status=status.HTTP_400_BAD_REQUEST,
    )


class VenueScoped(viewsets.ModelViewSet):
    permission_classes = [HasVenuePermission]

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    @property
    def venue(self):
        return get_object_or_404(Venue, pk=self.kwargs["venue_id"])

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "venue": self.venue}


class PriceRuleViewSet(VenueScoped):
    serializer_class = PriceRuleSerializer
    required_permission = Perm.PRICING_MANAGE

    def get_queryset(self):
        return PriceRule.objects.filter(venue_id=self.kwargs["venue_id"]).select_related("court")


class HolidayViewSet(VenueScoped):
    serializer_class = HolidaySerializer
    required_permission = Perm.PRICING_MANAGE

    def get_queryset(self):
        return Holiday.objects.filter(venue_id=self.kwargs["venue_id"])

    def perform_create(self, serializer):
        serializer.save(venue=self.venue)


class QuoteView(APIView):
    """What a slot would cost, before anyone commits to it.

    Public: the price picker needs it before sign-in.
    """

    permission_classes = [AllowAny]

    def post(self, request):
        s = QuerySerializer(data=request.data)
        s.is_valid(raise_exception=True)

        court = get_object_or_404(Court, pk=s.validated_data["court"])
        priced = quote(court, s.validated_data["start_at"], s.validated_data["end_at"])
        return Response(
            {
                "amount": priced["amount"],
                "breakdown": priced["breakdown"],
                "advance_due": advance_due(court.venue, priced["amount"]),
            }
        )


class PaymentViewSet(viewsets.ModelViewSet):
    """Money taken at the counter. Requires `payment.record` at the venue."""

    permission_classes = [HasVenuePermission]
    serializer_class = PaymentSerializer
    required_permission = Perm.PAYMENT_RECORD
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def get_queryset(self):
        qs = Payment.objects.filter(
            booking__court__venue_id=self.kwargs["venue_id"]
        ).select_related("recorded_by", "booking")
        if on := self.request.query_params.get("date"):
            day = parse_date(on)
            if day:
                qs = qs.filter(recorded_at__date=day)
        if booking := self.request.query_params.get("booking"):
            qs = qs.filter(booking_id=booking)
        return qs

    def perform_create(self, serializer):
        booking = serializer.validated_data["booking"]
        if booking.court.venue_id != int(self.kwargs["venue_id"]):
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"booking": "That booking belongs to a different venue."})
        payment = serializer.save(recorded_by=self.request.user)

        from apps.notifications.services import notify_payment_received

        notify_payment_received(payment)


class SplitView(APIView):
    """Split one booking's bill across the players at the counter.

    GET previews the arithmetic; POST records it. Both live behind
    `payment.record`, because a split is just several payments.
    """

    permission_classes = [HasVenuePermission]
    required_permission = Perm.PAYMENT_RECORD

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def _booking(self, venue_id, booking_id):
        return get_object_or_404(Booking, pk=booking_id, court__venue_id=venue_id)

    def get(self, request, venue_id, booking_id):
        booking = self._booking(venue_id, booking_id)
        try:
            ways = int(request.query_params.get("ways", 2))
        except (TypeError, ValueError):
            ways = 2
        try:
            return Response(split_preview(booking, ways))
        except DjangoValidationError as e:
            return as_400(e)

    def post(self, request, venue_id, booking_id):
        booking = self._booking(venue_id, booking_id)
        try:
            result = record_split(
                booking, request.data.get("parts") or [], by=request.user
            )
        except DjangoValidationError as e:
            return as_400(e)
        return Response(result)


class TakingsView(APIView):
    """End-of-day cash-up for one venue.

    Splits by method because the cash drawer and the eSewa statement get
    reconciled separately.
    """

    permission_classes = [HasVenuePermission]
    required_permission = Perm.PAYMENT_RECORD

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def get(self, request, venue_id):
        day = parse_date(request.query_params.get("date"))
        if day is None:
            return Response({"date": ["Use YYYY-MM-DD."]}, status=status.HTTP_400_BAD_REQUEST)

        bookings = Booking.objects.filter(
            court__venue_id=venue_id, start_at__date=day, status__in=BLOCKING_STATUSES
        )

        # Everything below is scoped to the day's games, including advances taken
        # weeks earlier. Comparing "today's takings" against "today's bookings"
        # would be two different populations and would never reconcile.
        payments = Payment.objects.filter(booking__in=bookings)
        by_method = {
            row["method"]: row["total"]
            for row in payments.values("method").annotate(total=Sum("amount"))
        }

        court_value = bookings.aggregate(total=Sum("price"))["total"] or Decimal("0.00")
        # Extras sold with the day's games. Counted here because the counter has
        # to collect them, but never part of the commission base.
        addons_value = BookingAddOn.objects.filter(booking__in=bookings).aggregate(
            total=Sum(F("quantity") * F("unit_price"))
        )["total"] or Decimal("0.00")
        expected = court_value + addons_value
        collected = payments.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

        # Money that physically crossed the counter today, whatever it was for.
        # This is the number that reconciles against the cash drawer.
        drawer = Payment.objects.filter(
            booking__court__venue_id=venue_id, recorded_at__date=day
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

        # Bookings on the day that still owe money, so staff know who to chase
        # before closing up.
        outstanding = [
            {
                "id": b.id,
                "who": b.who,
                "court": b.court.name,
                "start_at": b.start_at,
                "price": b.price,
                "addons_total": b.addons_total,
                "total_due": b.total_due,
                "paid": b.amount_paid,
                "balance": b.balance,
            }
            for b in bookings.select_related("court", "user").prefetch_related(
                "payments", "addon_lines"
            )
            if b.balance > 0
        ]

        return Response(
            {
                "date": day.isoformat(),
                "expected": expected,
                "court_value": court_value,
                "addons_value": addons_value,
                "collected": collected,
                "taken_today": drawer,
                "by_method": by_method,
                "outstanding": outstanding,
                "outstanding_total": sum((o["balance"] for o in outstanding), Decimal("0.00")),
            }
        )


class PlatformRevenueView(APIView):
    """Booked value and collected cash per venue, for the platform panel."""

    permission_classes = [IsPlatformAdmin]

    def get(self, request):
        rows = []
        for venue in Venue.objects.all().order_by("name"):
            bookings = Booking.objects.filter(
                court__venue=venue, status__in=BLOCKING_STATUSES
            )
            booked = bookings.aggregate(total=Sum("price"))["total"] or Decimal("0.00")
            collected = Payment.objects.filter(
                booking__court__venue=venue
            ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
            rows.append(
                {
                    "id": venue.id,
                    "name": venue.name,
                    "slug": venue.slug,
                    "city": venue.city,
                    "bookings": bookings.count(),
                    "booked_value": booked,
                    "collected": collected,
                    "outstanding": max(booked - collected, Decimal("0.00")),
                    "has_pricing": venue.price_rules.filter(is_active=True).exists(),
                }
            )
        return Response(rows)
