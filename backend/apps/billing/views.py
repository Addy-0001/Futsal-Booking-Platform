from datetime import date
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Perm
from apps.accounts.permissions import HasVenuePermission, IsPlatformAdmin
from apps.bookings.models import Source
from apps.platformops.services import record
from apps.platformops.views import AuditedModelViewSet
from apps.venues.models import Venue
from apps.venues.views import parse_date

from .models import CommissionEntry, EntryReason, Settlement, SettlementStatus
from .services import outstanding_for


class CommissionEntrySerializer(serializers.ModelSerializer):
    venue_name = serializers.CharField(source="venue.name", read_only=True)
    who = serializers.CharField(source="booking.who", read_only=True, default="")
    booked_for = serializers.DateTimeField(source="booking.start_at", read_only=True)
    is_settled = serializers.BooleanField(read_only=True)

    class Meta:
        model = CommissionEntry
        fields = (
            "id",
            "venue",
            "venue_name",
            "booking",
            "who",
            "booked_for",
            "reason",
            "basis_amount",
            "rate_percent",
            "amount",
            "note",
            "settlement",
            "is_settled",
            "created_at",
        )
        read_only_fields = ("id", "venue_name", "who", "booked_for", "is_settled", "created_at")


class SettlementSerializer(serializers.ModelSerializer):
    venue_name = serializers.CharField(source="venue.name", read_only=True)
    entry_count = serializers.SerializerMethodField()

    class Meta:
        model = Settlement
        fields = (
            "id",
            "venue",
            "venue_name",
            "period_start",
            "period_end",
            "total",
            "status",
            "reference",
            "note",
            "entry_count",
            "issued_at",
            "paid_at",
            "created_at",
        )
        read_only_fields = ("id", "total", "issued_at", "paid_at", "created_at")

    def get_entry_count(self, obj):
        return obj.entries.count()


class CommissionEntryViewSet(AuditedModelViewSet):
    """The ledger. Booking entries are written automatically; only manual
    adjustments are created by hand, and nothing here is ever edited."""

    audit_name = "commission"
    serializer_class = CommissionEntrySerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = CommissionEntry.objects.select_related("venue", "booking__user")
        params = self.request.query_params
        if venue := params.get("venue"):
            qs = qs.filter(venue_id=venue)
        if params.get("unsettled") == "true":
            qs = qs.filter(settlement__isnull=True)
        if reason := params.get("reason"):
            qs = qs.filter(reason=reason)
        return qs

    def audit_venue(self, instance):
        return instance.venue

    def perform_create(self, serializer):
        # Only manual adjustments. Booking commission is never typed by hand.
        instance = serializer.save(
            reason=EntryReason.ADJUSTMENT, booking=None, created_by=self.request.user
        )
        record(
            self.request,
            "commission.adjust",
            instance,
            venue=instance.venue,
            after={"amount": str(instance.amount), "note": instance.note},
            summary=f"Adjusted {instance.venue} by Rs. {instance.amount}",
        )


class SettlementViewSet(AuditedModelViewSet):
    audit_name = "settlement"
    serializer_class = SettlementSerializer

    def get_queryset(self):
        qs = Settlement.objects.select_related("venue")
        params = self.request.query_params
        if venue := params.get("venue"):
            qs = qs.filter(venue_id=venue)
        if state := params.get("status"):
            qs = qs.filter(status=state)
        return qs

    def audit_venue(self, instance):
        return instance.venue

    def perform_create(self, serializer):
        """Draw a line under everything unsettled in the period."""
        settlement = serializer.save(created_by=self.request.user)

        # Claim the entries. `settlement__isnull` keeps this idempotent: an entry
        # already on another invoice is never pulled onto a second one.
        claimed = CommissionEntry.objects.filter(
            venue=settlement.venue,
            settlement__isnull=True,
            created_at__date__gte=settlement.period_start,
            created_at__date__lte=settlement.period_end,
        ).update(settlement=settlement)

        settlement.recalculate()
        record(
            self.request,
            "settlement.create",
            settlement,
            venue=settlement.venue,
            after={"total": str(settlement.total), "entries": claimed},
            summary=f"Invoiced {settlement.venue} Rs. {settlement.total} "
            f"({claimed} entries)",
        )

    @action(detail=True, methods=["post"])
    def issue(self, request, pk=None):
        settlement = self.get_object()
        settlement.status = SettlementStatus.ISSUED
        settlement.issued_at = timezone.now()
        settlement.save(update_fields=["status", "issued_at"])
        record(
            request,
            "settlement.issue",
            settlement,
            venue=settlement.venue,
            summary=f"Issued {settlement}",
        )
        return Response(SettlementSerializer(settlement).data)

    @action(detail=True, methods=["post"], url_path="mark-paid")
    def mark_paid(self, request, pk=None):
        settlement = self.get_object()
        settlement.mark_paid(request.data.get("reference", ""))
        record(
            request,
            "settlement.paid",
            settlement,
            venue=settlement.venue,
            summary=f"Marked paid: {settlement}",
        )
        return Response(SettlementSerializer(settlement).data)

    @action(detail=True, methods=["post"])
    def void(self, request, pk=None):
        settlement = self.get_object()
        settlement.void()
        record(
            request,
            "settlement.void",
            settlement,
            venue=settlement.venue,
            summary=f"Voided settlement {settlement.pk}, entries released",
        )
        return Response(SettlementSerializer(settlement).data)


class PayablesView(APIView):
    """What every venue currently owes, and why.

    The platform's answer to "who has not paid us".
    """

    permission_classes = [IsPlatformAdmin]

    def get(self, request):
        rows = []
        for venue in Venue.objects.all().order_by("name"):
            entries = CommissionEntry.objects.filter(venue=venue)
            unsettled = entries.filter(settlement__isnull=True)

            earned = entries.aggregate(t=Sum("amount"))["t"] or Decimal("0.00")
            invoiced = (
                Settlement.objects.filter(venue=venue)
                .exclude(status=SettlementStatus.VOID)
                .aggregate(t=Sum("total"))["t"]
                or Decimal("0.00")
            )
            paid = (
                Settlement.objects.filter(venue=venue, status=SettlementStatus.PAID).aggregate(
                    t=Sum("total")
                )["t"]
                or Decimal("0.00")
            )

            rows.append(
                {
                    "venue": venue.id,
                    "name": venue.name,
                    "city": venue.city,
                    "commission_percent": venue.commission_percent,
                    "earned": earned,
                    "unsettled": unsettled.aggregate(t=Sum("amount"))["t"] or Decimal("0.00"),
                    "unsettled_entries": unsettled.count(),
                    "invoiced": invoiced,
                    "paid": paid,
                    "outstanding": invoiced - paid,
                }
            )
        return Response(rows)


class CommissionSummaryView(APIView):
    """Platform-wide totals, split by where the booking came from.

    Counter bookings are shown so the split is visible: they are the venue's own
    trade and earn nothing, which is the whole point of the rule.
    """

    permission_classes = [IsPlatformAdmin]

    def get(self, request):
        from apps.bookings.models import BLOCKING_STATUSES, Booking

        # parse_date() defaults to today when given nothing, which is right for a
        # day view and wrong here: an absent range means "everything".
        raw_from = request.query_params.get("from")
        raw_to = request.query_params.get("to")
        start = parse_date(raw_from) if raw_from else date(2000, 1, 1)
        end = parse_date(raw_to) if raw_to else date(2100, 1, 1)
        if start is None or end is None:
            return Response(
                {"detail": "Use YYYY-MM-DD for from and to."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        bookings = Booking.objects.filter(
            status__in=BLOCKING_STATUSES,
            start_at__date__gte=start,
            start_at__date__lte=end,
            price__isnull=False,
        )
        split = bookings.aggregate(
            online_value=Sum("price", filter=Q(source=Source.ONLINE)),
            counter_value=Sum("price", filter=Q(source=Source.COUNTER)),
            online_count=Count("id", filter=Q(source=Source.ONLINE)),
            counter_count=Count("id", filter=Q(source=Source.COUNTER)),
        )

        entries = CommissionEntry.objects.filter(
            created_at__date__gte=start, created_at__date__lte=end
        )
        return Response(
            {
                "online": {
                    "bookings": split["online_count"] or 0,
                    "value": split["online_value"] or Decimal("0.00"),
                },
                "counter": {
                    "bookings": split["counter_count"] or 0,
                    "value": split["counter_value"] or Decimal("0.00"),
                },
                "commission_earned": entries.aggregate(t=Sum("amount"))["t"]
                or Decimal("0.00"),
                "unsettled": CommissionEntry.objects.filter(
                    settlement__isnull=True
                ).aggregate(t=Sum("amount"))["t"]
                or Decimal("0.00"),
            }
        )


class VenueStatementView(APIView):
    """What this venue owes the platform, for the venue's own panel.

    Gated on `payout.view`, which owners hold and managers do not.
    """

    permission_classes = [HasVenuePermission]
    required_permission = Perm.PAYOUT_VIEW

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def get(self, request, venue_id):
        venue = get_object_or_404(Venue, pk=venue_id)
        entries = CommissionEntry.objects.filter(venue=venue).select_related("booking__user")

        return Response(
            {
                "commission_percent": venue.commission_percent,
                "outstanding": outstanding_for(venue),
                "settlements": SettlementSerializer(
                    Settlement.objects.filter(venue=venue).exclude(
                        status=SettlementStatus.DRAFT
                    ),
                    many=True,
                ).data,
                "recent_entries": CommissionEntrySerializer(
                    entries.filter(settlement__isnull=True)[:50], many=True
                ).data,
            }
        )


class PreviewCommissionView(APIView):
    """What a rate change would have cost this venue over the last 30 days.

    Renegotiating blind is how a rate gets agreed that neither side understood.
    """

    permission_classes = [IsPlatformAdmin]

    def get(self, request, venue_id):
        from apps.bookings.models import BLOCKING_STATUSES, Booking

        venue = get_object_or_404(Venue, pk=venue_id)
        since = timezone.now() - timezone.timedelta(days=30)

        online_value = Booking.objects.filter(
            court__venue=venue,
            source=Source.ONLINE,
            status__in=BLOCKING_STATUSES,
            created_at__gte=since,
            price__isnull=False,
        ).aggregate(t=Sum("price"))["t"] or Decimal("0.00")

        try:
            rate = Decimal(str(request.query_params.get("rate", venue.commission_percent)))
        except (TypeError, ValueError, ArithmeticError):
            return Response(
                {"rate": ["Enter a percentage."]}, status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            {
                "days": 30,
                "online_value": online_value,
                "current_rate": venue.commission_percent,
                "preview_rate": rate,
                "current_commission": (
                    online_value * venue.commission_percent / Decimal(100)
                ).quantize(Decimal("0.01")),
                "preview_commission": (online_value * rate / Decimal(100)).quantize(
                    Decimal("0.01")
                ),
            }
        )
