"""Cross-venue management for every remaining model.

The venue-scoped endpoints under /api/admin/venues/{id}/ are what a venue's own
staff use. These are the platform operator's equivalent: same models, no venue in
the URL, filterable across the whole estate, and audited on every write.
"""

from decimal import Decimal

from django.db.models import Q, Sum
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import IsPlatformAdmin
from apps.bookings.models import BLOCKING_STATUSES, BlockedSlot, Booking, Status
from apps.bookings.serializers import BlockedSlotSerializer, BookingSerializer
from apps.pricing.models import Holiday, PriceRule
from apps.pricing.payments import Payment
from apps.pricing.serializers import (
    HolidaySerializer,
    PaymentSerializer,
    PriceRuleSerializer,
)
from apps.venues.models import Court, OpeningHours, Sport
from apps.venues.serializers import (
    CourtSerializer,
    CourtWriteSerializer,
    OpeningHoursSerializer,
    SportSerializer,
)
from apps.venues.views import parse_date

from .views import AuditedModelViewSet


class VenueFiltered(AuditedModelViewSet):
    """Shared `?venue=` filtering. Every screen here is venue-scoped in practice."""

    venue_path = "venue_id"

    def filter_venue(self, qs):
        if venue := self.request.query_params.get("venue"):
            return qs.filter(**{self.venue_path: venue})
        return qs


class PlatformSportViewSet(AuditedModelViewSet):
    """Sports are global, shared by every venue. Only the platform edits them."""

    audit_name = "sport"
    serializer_class = SportSerializer
    queryset = Sport.objects.all()

    def audit_venue(self, instance):
        return None

    def perform_destroy(self, instance):
        if instance.courts.exists():
            raise serializers.ValidationError(
                {"detail": "Courts still use this sport. Deactivate it instead."}
            )
        super().perform_destroy(instance)


class PlatformCourtViewSet(VenueFiltered):
    audit_name = "court"

    def get_queryset(self):
        return self.filter_venue(
            Court.objects.select_related("sport", "venue", "parent")
        ).order_by("venue__name", "sort_order")

    def get_serializer_class(self):
        return CourtSerializer if self.request.method in ("GET", "HEAD") else CourtWriteSerializer

    def get_serializer_context(self):
        # CourtWriteSerializer validates the parent belongs to the same venue.
        venue = None
        if self.request.method not in ("GET", "HEAD"):
            venue_id = self.request.data.get("venue") or self.request.query_params.get("venue")
            if self.kwargs.get("pk"):
                venue = self.get_object().venue
            elif venue_id:
                from apps.venues.models import Venue

                venue = Venue.objects.filter(pk=venue_id).first()
        return {**super().get_serializer_context(), "venue": venue}

    def perform_create(self, serializer):
        # CourtWriteSerializer takes the venue from context, not the payload.
        instance = serializer.save()
        self._audit_created(instance)

    def _audit_created(self, instance):
        from .services import record, snapshot

        record(
            self.request,
            "court.create",
            instance,
            venue=instance.venue,
            after=snapshot(instance),
            summary=f"Created {instance}",
        )

    def perform_destroy(self, instance):
        # Courts carry booking history. Retire rather than delete.
        from .services import record, snapshot

        before = snapshot(instance)
        instance.is_active = False
        instance.save(update_fields=["is_active"])
        record(
            self.request,
            "court.retire",
            instance,
            venue=instance.venue,
            before=before,
            after=snapshot(instance),
            summary=f"Retired {instance}",
        )


class PlatformHoursSerializer(OpeningHoursSerializer):
    """The venue-facing serializer is read-only about which venue it belongs to.
    The platform sets that explicitly, so it needs the field."""

    class Meta(OpeningHoursSerializer.Meta):
        fields = ("id", "venue") + tuple(OpeningHoursSerializer.Meta.fields)

    def validate(self, attrs):
        opens = attrs.get("opens_at") or getattr(self.instance, "opens_at", None)
        closes = attrs.get("closes_at") or getattr(self.instance, "closes_at", None)
        if opens and closes and closes <= opens:
            raise serializers.ValidationError(
                {"closes_at": "Closing time must be after opening time."}
            )
        return attrs


class PlatformHoursViewSet(VenueFiltered):
    """Opening hours. Without this screen they are not editable anywhere."""

    audit_name = "hours"
    serializer_class = PlatformHoursSerializer

    def get_queryset(self):
        return self.filter_venue(OpeningHours.objects.select_related("venue")).order_by(
            "venue__name", "weekday"
        )

    def audit_venue(self, instance):
        return instance.venue


class PlatformBookingViewSet(VenueFiltered):
    audit_name = "booking"
    serializer_class = BookingSerializer
    venue_path = "court__venue_id"

    def get_queryset(self):
        qs = self.filter_venue(
            Booking.objects.select_related(
                "court__venue", "court__sport", "user"
            ).prefetch_related("payments")
        )
        params = self.request.query_params
        if on := params.get("date"):
            if day := parse_date(on):
                qs = qs.filter(start_at__date=day)
        if status_filter := params.get("status"):
            qs = qs.filter(status=status_filter)
        if unpaid := params.get("unpaid"):
            if unpaid == "true":
                qs = qs.filter(status__in=BLOCKING_STATUSES, price__isnull=False)
        if q := params.get("q"):
            qs = qs.filter(
                Q(guest_name__icontains=q)
                | Q(guest_phone__icontains=q)
                | Q(user__full_name__icontains=q)
                | Q(user__phone__icontains=q)
            )
        return qs.order_by("-start_at")

    def audit_venue(self, instance):
        return instance.court.venue

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        from .services import record, snapshot

        booking = self.get_object()
        before = snapshot(booking)
        booking.cancel()
        record(
            request,
            "booking.cancel",
            booking,
            venue=booking.court.venue,
            before=before,
            after=snapshot(booking),
            summary=f"Cancelled {booking}",
        )
        return Response(BookingSerializer(booking).data)

    @action(detail=False, methods=["post"], url_path="bulk-cancel")
    def bulk_cancel(self, request):
        """Cancel several bookings at once, e.g. a rained-off evening."""
        from .services import record

        ids = request.data.get("ids") or []
        reason = request.data.get("reason", "")
        if not ids:
            return Response({"ids": ["Pick at least one booking."]},
                            status=status.HTTP_400_BAD_REQUEST)

        bookings = list(self.get_queryset().filter(pk__in=ids).exclude(status=Status.CANCELLED))
        for booking in bookings:
            booking.cancel()

        # One audit row for the batch, naming the count, rather than N rows that
        # bury the rest of the log.
        record(
            request,
            "booking.bulk_cancel",
            None,
            summary=f"Cancelled {len(bookings)} bookings"
            + (f": {reason}" if reason else ""),
        )
        return Response({"cancelled": len(bookings)})


class PlatformBlockViewSet(VenueFiltered):
    audit_name = "block"
    serializer_class = BlockedSlotSerializer
    venue_path = "court__venue_id"

    def get_queryset(self):
        return self.filter_venue(
            BlockedSlot.objects.select_related("court__venue")
        ).order_by("-start_at")

    def audit_venue(self, instance):
        return instance.court.venue


class PlatformPriceRuleViewSet(VenueFiltered):
    audit_name = "price_rule"
    serializer_class = PriceRuleSerializer

    def get_queryset(self):
        return self.filter_venue(
            PriceRule.objects.select_related("venue", "court")
        ).order_by("venue__name", "kind", "starts_at")

    def get_serializer_context(self):
        venue = None
        if self.kwargs.get("pk"):
            venue = self.get_object().venue
        elif venue_id := self.request.data.get("venue"):
            from apps.venues.models import Venue

            venue = Venue.objects.filter(pk=venue_id).first()
        return {**super().get_serializer_context(), "venue": venue}

    def audit_venue(self, instance):
        return instance.venue


class PlatformHolidaySerializer(HolidaySerializer):
    """Venue is implicit in the venue-scoped route, explicit here."""

    class Meta(HolidaySerializer.Meta):
        fields = ("venue",) + tuple(HolidaySerializer.Meta.fields)


class PlatformHolidayViewSet(VenueFiltered):
    audit_name = "holiday"
    serializer_class = PlatformHolidaySerializer

    def get_queryset(self):
        return self.filter_venue(Holiday.objects.select_related("venue")).order_by("date")

    def audit_venue(self, instance):
        return instance.venue


class PlatformPaymentSerializer(PaymentSerializer):
    """Adds the booking context an operator needs when reviewing money."""

    venue_name = serializers.CharField(source="booking.court.venue.name", read_only=True)
    who = serializers.CharField(source="booking.who", read_only=True)
    booking_price = serializers.DecimalField(
        source="booking.price", max_digits=10, decimal_places=2, read_only=True
    )

    class Meta(PaymentSerializer.Meta):
        fields = PaymentSerializer.Meta.fields + ("venue_name", "who", "booking_price")

    def validate_amount(self, value):
        # Overrides the venue-level rule: a platform operator may go negative,
        # because a refund is how money comes back out.
        return value

    def validate(self, attrs):
        amount = attrs.get("amount")
        booking = attrs.get("booking") or getattr(self.instance, "booking", None)

        if amount is not None and amount == 0:
            raise serializers.ValidationError({"amount": "Enter an amount."})

        # A refund is a negative payment. It must not take the booking below zero,
        # or the ledger stops reconciling with the cash that actually moved.
        if amount is not None and amount < 0 and booking:
            already = booking.amount_paid
            if abs(amount) > already:
                raise serializers.ValidationError(
                    {
                        "amount": f"Only Rs. {already} was taken for this booking, "
                        f"so it cannot be refunded by more."
                    }
                )
        return attrs


class PlatformPaymentViewSet(VenueFiltered):
    """Every payment, plus refunds.

    A refund is a negative payment against the same booking. That keeps one
    ledger instead of two tables that have to be reconciled against each other.
    """

    audit_name = "payment"
    serializer_class = PlatformPaymentSerializer
    venue_path = "booking__court__venue_id"

    def get_queryset(self):
        qs = self.filter_venue(
            Payment.objects.select_related(
                "booking__court__venue", "booking__user", "recorded_by"
            )
        )
        params = self.request.query_params
        if on := params.get("date"):
            if day := parse_date(on):
                qs = qs.filter(recorded_at__date=day)
        if params.get("refunds") == "true":
            qs = qs.filter(amount__lt=0)
        if method := params.get("method"):
            qs = qs.filter(method=method)
        return qs.order_by("-recorded_at")

    def audit_venue(self, instance):
        return instance.booking.court.venue

    def perform_create(self, serializer):
        instance = serializer.save(recorded_by=self.request.user)
        from .services import record, snapshot

        kind = "payment.refund" if instance.amount < 0 else "payment.create"
        record(
            self.request,
            kind,
            instance,
            venue=instance.booking.court.venue,
            after=snapshot(instance),
            summary=f"{'Refunded' if instance.amount < 0 else 'Recorded'} "
            f"Rs. {abs(instance.amount)} on booking {instance.booking_id}",
        )

    @action(detail=False, methods=["get"])
    def summary(self, request):
        """Totals for whatever filter is applied, so the screen can show a footer."""
        qs = self.get_queryset()
        taken = qs.filter(amount__gt=0).aggregate(t=Sum("amount"))["t"] or Decimal("0.00")
        refunded = qs.filter(amount__lt=0).aggregate(t=Sum("amount"))["t"] or Decimal("0.00")
        return Response(
            {"taken": taken, "refunded": abs(refunded), "net": taken + refunded}
        )
