from django.shortcuts import get_object_or_404
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Perm
from apps.accounts.permissions import HasVenuePermission, IsPlatformAdmin
from apps.platformops.services import record as audit
from apps.venues.models import Venue

from .models import ConductRecord, Severity
from .serializers import RecordSerializer
from .services import lift, no_show_counts


class VenueConductViewSet(viewsets.ModelViewSet):
    """One venue's flags and bans. Never reaches beyond this venue."""

    permission_classes = [HasVenuePermission]
    required_permission = Perm.CONDUCT_MANAGE
    serializer_class = RecordSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def get_queryset(self):
        # Platform-wide records are visible but not editable here: a venue should
        # know why a number is blocked even when it was not their doing.
        from django.db.models import Q

        return ConductRecord.objects.filter(
            Q(venue_id=self.kwargs["venue_id"]) | Q(venue__isnull=True)
        ).select_related("venue")

    def perform_create(self, serializer):
        serializer.save(
            venue_id=self.kwargs["venue_id"], created_by=self.request.user
        )

    @action(detail=True, methods=["post"])
    def lift(self, request, venue_id=None, pk=None):
        """Take a flag or ban off. A venue may only lift its own."""
        record = self.get_object()
        if record.venue_id is None:
            return Response(
                {"detail": "That restriction was set by Booksal. Contact support."},
                status=403,
            )
        return Response(RecordSerializer(lift(record, by=request.user)).data)

    @action(detail=False, methods=["get"], url_path="no-shows")
    def no_shows(self, request, venue_id=None):
        """Numbers that keep not turning up, with the evidence."""
        venue = get_object_or_404(Venue, pk=venue_id)
        return Response(no_show_counts(venue))


class ConductCheckView(APIView):
    """What staff should know about a number before taking a walk-in booking."""

    permission_classes = [HasVenuePermission]
    required_permission = Perm.BOOKING_CREATE

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def get(self, request, venue_id):
        from apps.accounts.validators import normalize_phone
        from django.core.exceptions import ValidationError as DjangoValidationError

        from .services import flags_for

        raw = request.query_params.get("phone", "")
        try:
            phone = normalize_phone(raw)
        except DjangoValidationError:
            return Response({"phone": raw, "records": [], "blocked": False})

        venue = get_object_or_404(Venue, pk=venue_id)
        records = flags_for(phone, venue)
        return Response(
            {
                "phone": phone,
                "records": records,
                "blocked": any(r["severity"] == Severity.BAN for r in records),
            }
        )


class PlatformConductViewSet(viewsets.ModelViewSet):
    """Every record, plus the power to ban across the whole platform.

    A venue-scoped ban is one venue's business. Only an operator can decide
    somebody should be off every pitch on Booksal, and it is audited.
    """

    permission_classes = [IsPlatformAdmin]
    serializer_class = RecordSerializer

    def get_queryset(self):
        qs = ConductRecord.objects.select_related("venue", "created_by")
        params = self.request.query_params
        if venue := params.get("venue"):
            qs = qs.filter(venue_id=venue)
        if params.get("scope") == "platform":
            qs = qs.filter(venue__isnull=True)
        if phone := params.get("phone"):
            qs = qs.filter(phone__contains=phone)
        return qs

    def perform_create(self, serializer):
        record = serializer.save(created_by=self.request.user)
        audit(self.request, "conduct.create", record, venue=record.venue)

    def perform_update(self, serializer):
        record = serializer.save()
        audit(self.request, "conduct.update", record, venue=record.venue)

    def perform_destroy(self, instance):
        audit(self.request, "conduct.delete", instance, venue=instance.venue)
        instance.delete()

    @action(detail=True, methods=["post"])
    def lift(self, request, pk=None):
        record = self.get_object()
        audit(request, "conduct.lift", record, venue=record.venue)
        return Response(RecordSerializer(lift(record, by=request.user)).data)
