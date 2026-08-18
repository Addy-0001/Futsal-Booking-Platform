from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import SAFE_METHODS, AllowAny, BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import IsPlatformAdmin

from .models import FreeAgent, GameJoin, GameListing, JoinStatus, ListingStatus
from .serializers import FreeAgentSerializer, JoinSerializer, ListingDetailSerializer, ListingSerializer
from .services import decide, join, leave


def as_400(error):
    return Response(
        error.message_dict if hasattr(error, "message_dict") else {"detail": error.messages},
        status=status.HTTP_400_BAD_REQUEST,
    )


class ReadAnyWriteOwner(BasePermission):
    """Anyone may browse. Only the host may change their own listing."""

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        owner = getattr(obj, "host_id", None) or getattr(obj, "player_id", None)
        return owner == request.user.id or request.user.is_platform_admin


class ListingViewSet(viewsets.ModelViewSet):
    """The board: games looking for players."""

    permission_classes = [ReadAnyWriteOwner]

    def get_queryset(self):
        qs = GameListing.objects.select_related("host", "venue", "sport").prefetch_related(
            "joins__player"
        )
        params = self.request.query_params

        # Default view is what a player can actually act on.
        if params.get("all") != "true":
            qs = qs.filter(
                status__in=(ListingStatus.OPEN, ListingStatus.FULL),
                starts_at__gte=timezone.now(),
            )
        if sport := params.get("sport"):
            qs = qs.filter(sport__slug=sport)
        if venue := params.get("venue"):
            qs = qs.filter(venue__slug=venue)
        if level := params.get("level"):
            qs = qs.filter(level__in=[level, "any"])
        if q := params.get("q"):
            qs = qs.filter(
                Q(title__icontains=q) | Q(area__icontains=q) | Q(venue__name__icontains=q)
            )
        return qs

    def get_serializer_class(self):
        return ListingDetailSerializer if self.action == "retrieve" else ListingSerializer

    def perform_create(self, serializer):
        serializer.save(host=self.request.user)

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def join(self, request, pk=None):
        listing = self.get_object()
        try:
            entry = join(listing, request.user, request.data.get("message", ""))
        except DjangoValidationError as e:
            return as_400(e)
        return Response(
            JoinSerializer(entry, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def leave(self, request, pk=None):
        listing = self.get_object()
        entry = get_object_or_404(GameJoin, listing=listing, player=request.user)
        leave(entry)
        return Response(JoinSerializer(entry, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def decide(self, request, pk=None):
        """Host accepts or declines someone waiting, or removes a player."""
        listing = self.get_object()
        if listing.host_id != request.user.id and not request.user.is_platform_admin:
            return Response({"detail": "Not your game."}, status=status.HTTP_403_FORBIDDEN)

        entry = get_object_or_404(GameJoin, listing=listing, pk=request.data.get("join"))
        choice = request.data.get("decision")

        try:
            if choice == "accept":
                decide(entry, True)
            elif choice == "decline":
                decide(entry, False)
            elif choice == "remove":
                leave(entry, removed_by_host=True)
            else:
                return Response(
                    {"decision": ["accept, decline or remove."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        except DjangoValidationError as e:
            return as_400(e)

        return Response(JoinSerializer(entry, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def close(self, request, pk=None):
        listing = self.get_object()
        if listing.host_id != request.user.id and not request.user.is_platform_admin:
            return Response({"detail": "Not your game."}, status=status.HTTP_403_FORBIDDEN)
        listing.status = ListingStatus.CLOSED
        listing.save(update_fields=["status"])
        return Response(ListingSerializer(listing, context=self.get_serializer_context()).data)

    @action(detail=False, methods=["get"], permission_classes=[IsAuthenticated])
    def mine(self, request):
        """Games I am hosting, and games I have joined."""
        hosting = GameListing.objects.filter(host=request.user).select_related(
            "venue", "sport", "host"
        ).prefetch_related("joins__player")
        joined = GameListing.objects.filter(
            joins__player=request.user,
            joins__status__in=(JoinStatus.JOINED, JoinStatus.PENDING),
        ).select_related("venue", "sport", "host").prefetch_related("joins__player").distinct()

        ctx = self.get_serializer_context()
        return Response(
            {
                "hosting": ListingSerializer(hosting, many=True, context=ctx).data,
                "joined": ListingSerializer(joined, many=True, context=ctx).data,
            }
        )


class FreeAgentViewSet(viewsets.ModelViewSet):
    """Players advertising themselves, so hosts can go looking."""

    permission_classes = [ReadAnyWriteOwner]
    serializer_class = FreeAgentSerializer

    def get_queryset(self):
        qs = FreeAgent.objects.select_related("player").prefetch_related("sports")
        params = self.request.query_params
        if params.get("all") != "true":
            qs = qs.filter(is_active=True, player__is_active=True)
        if sport := params.get("sport"):
            qs = qs.filter(sports__slug=sport)
        if level := params.get("level"):
            qs = qs.filter(level__in=[level, "any"])
        if q := params.get("q"):
            qs = qs.filter(Q(areas__icontains=q) | Q(availability__icontains=q))
        return qs.distinct()

    def perform_create(self, serializer):
        serializer.save(player=self.request.user)

    @action(detail=False, methods=["get", "put", "delete"],
            permission_classes=[IsAuthenticated], url_path="me")
    def me(self, request):
        """One profile per player, so this is the only endpoint they need."""
        profile = FreeAgent.objects.filter(player=request.user).first()

        if request.method == "GET":
            if not profile:
                return Response(None)
            return Response(
                FreeAgentSerializer(profile, context=self.get_serializer_context()).data
            )

        if request.method == "DELETE":
            if profile:
                profile.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)

        serializer = FreeAgentSerializer(
            profile, data=request.data, context=self.get_serializer_context()
        )
        serializer.is_valid(raise_exception=True)
        serializer.save(player=request.user)
        return Response(serializer.data)


class ModerationViewSet(viewsets.ReadOnlyModelViewSet):
    """Platform moderation. Everything, including closed and expired posts."""

    permission_classes = [IsPlatformAdmin]
    serializer_class = ListingSerializer

    def get_queryset(self):
        return GameListing.objects.select_related("host", "venue", "sport").prefetch_related(
            "joins__player"
        )

    @action(detail=True, methods=["post"])
    def takedown(self, request, pk=None):
        """Close a post that should not be up. Audited like any platform action."""
        from apps.platformops.services import record

        listing = self.get_object()
        listing.status = ListingStatus.CLOSED
        listing.save(update_fields=["status"])
        record(
            request,
            "listing.takedown",
            listing,
            summary=f"Closed listing: {listing.title}"
            + (f" ({request.data.get('reason')})" if request.data.get("reason") else ""),
        )
        return Response(ListingSerializer(listing, context=self.get_serializer_context()).data)
