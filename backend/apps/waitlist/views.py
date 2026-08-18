from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Perm
from apps.accounts.permissions import HasVenuePermission, IsPlatformAdmin
from apps.venues.models import Court, Venue

from .models import OPEN_STATUSES, WaitlistEntry
from .serializers import EntrySerializer, JoinSerializer
from .services import demand_for, join, leave


def as_400(error):
    return Response(
        error.message_dict if hasattr(error, "message_dict") else {"detail": error.messages},
        status=status.HTTP_400_BAD_REQUEST,
    )


class MyWaitlistViewSet(viewsets.ReadOnlyModelViewSet):
    """A player's own queue positions."""

    permission_classes = [IsAuthenticated]
    serializer_class = EntrySerializer

    def get_queryset(self):
        qs = WaitlistEntry.objects.filter(user=self.request.user).select_related(
            "court__venue", "user"
        )
        if self.request.query_params.get("open") == "true":
            qs = qs.filter(status__in=OPEN_STATUSES)
        return qs

    def create(self, request):
        s = JoinSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        court = get_object_or_404(
            Court, pk=s.validated_data["court"], is_active=True, venue__is_active=True
        )
        try:
            entry = join(
                court, s.validated_data["start_at"], s.validated_data["end_at"], request.user
            )
        except DjangoValidationError as e:
            return as_400(e)
        return Response(EntrySerializer(entry).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def leave(self, request, pk=None):
        entry = self.get_object()
        return Response(EntrySerializer(leave(entry)).data)


class VenueWaitlistView(APIView):
    """Who is waiting, and on what. A venue's clearest demand signal."""

    permission_classes = [HasVenuePermission]
    required_permission = Perm.BOOKING_VIEW

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def get(self, request, venue_id):
        venue = get_object_or_404(Venue, pk=venue_id)
        entries = WaitlistEntry.objects.filter(
            court__venue=venue, status__in=OPEN_STATUSES
        ).select_related("court", "user")
        return Response(
            {
                "entries": EntrySerializer(entries, many=True).data,
                # Grouped by slot, busiest first: what to think about opening more of.
                "demand": [
                    {
                        "court": row["court_id"],
                        "court_name": row["court__name"],
                        "start_at": row["start_at"],
                        "end_at": row["end_at"],
                        "waiting": row["waiting"],
                    }
                    for row in demand_for(venue)
                ],
            }
        )


class PlatformWaitlistViewSet(viewsets.ModelViewSet):
    """Every entry on the platform. An operator can remove one on request."""

    permission_classes = [IsPlatformAdmin]
    serializer_class = EntrySerializer
    http_method_names = ["get", "delete", "head", "options"]

    def get_queryset(self):
        qs = WaitlistEntry.objects.select_related("court__venue", "user")
        params = self.request.query_params
        if state := params.get("status"):
            qs = qs.filter(status=state)
        if venue := params.get("venue"):
            qs = qs.filter(court__venue_id=venue)
        return qs.order_by("-created_at")

    def perform_destroy(self, instance):
        from apps.platformops.services import record

        record(self.request, "waitlist.remove", instance, venue=instance.venue)
        leave(instance)
