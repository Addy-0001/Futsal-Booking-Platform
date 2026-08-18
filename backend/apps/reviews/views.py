from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import Perm
from apps.accounts.permissions import HasVenuePermission, IsPlatformAdmin
from apps.bookings.models import Booking, Status as BookingStatus
from apps.platformops.services import record
from apps.venues.models import Venue

from .models import Review, ReviewStatus, reviewable_bookings, venue_rating
from .serializers import (
    HideSerializer,
    PublicReviewSerializer,
    ReplySerializer,
    ReviewSerializer,
)


class VenueReviewsView(viewsets.ViewSet):
    """Published reviews for one venue. Public: this is discovery material."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def list(self, request):
        venue = get_object_or_404(
            Venue, slug=request.query_params.get("venue"), is_active=True
        )
        reviews = (
            Review.objects.filter(venue=venue, status=ReviewStatus.PUBLISHED)
            .select_related("author", "booking__court")
        )
        return Response(
            {
                "rating": venue_rating(venue),
                "reviews": PublicReviewSerializer(reviews, many=True).data,
            }
        )


class MyReviewViewSet(viewsets.ModelViewSet):
    """Writing and editing your own reviews."""

    permission_classes = [IsAuthenticated]
    serializer_class = ReviewSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return Review.objects.filter(author=self.request.user).select_related(
            "venue", "author", "booking__court"
        )

    def perform_create(self, serializer):
        booking = serializer.validated_data["booking"]
        serializer.save(author=self.request.user, venue=booking.court.venue)

    def create(self, request, *args, **kwargs):
        """A review has to be earned: your booking, played, and not yet rated."""
        booking = Booking.objects.filter(pk=request.data.get("booking")).first()
        if not booking or booking.user_id != request.user.id:
            return Response(
                {"booking": ["Review a game you played."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if booking.end_at > timezone.now():
            return Response(
                {"booking": ["That game has not been played yet."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if booking.status == BookingStatus.CANCELLED:
            return Response(
                {"booking": ["That booking was cancelled."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if hasattr(booking, "review"):
            return Response(
                {"booking": ["You have already reviewed that game."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().create(request, *args, **kwargs)

    @action(detail=False, methods=["get"])
    def pending(self, request):
        """Games worth prompting about: played recently and not yet rated."""
        return Response(
            [
                {
                    "booking": b.id,
                    "venue_name": b.court.venue.name,
                    "venue_slug": b.court.venue.slug,
                    "court_name": b.court.name,
                    "played_at": b.start_at,
                }
                for b in reviewable_bookings(request.user)
            ]
        )


class VenueModerationViewSet(viewsets.ReadOnlyModelViewSet):
    """A venue reading its own reviews, and replying once to each."""

    permission_classes = [HasVenuePermission]
    required_permission = Perm.VENUE_MANAGE
    serializer_class = ReviewSerializer

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def get_queryset(self):
        return Review.objects.filter(venue_id=self.kwargs["venue_id"]).select_related(
            "author", "booking__court", "venue"
        )

    def list(self, request, venue_id=None):
        venue = get_object_or_404(Venue, pk=venue_id)
        return Response(
            {
                "rating": venue_rating(venue),
                "reviews": ReviewSerializer(self.get_queryset(), many=True).data,
            }
        )

    @action(detail=True, methods=["post"])
    def reply(self, request, venue_id=None, pk=None):
        """Answer a review in public. A venue cannot hide or edit one."""
        review = self.get_object()
        s = ReplySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        review.reply = s.validated_data["reply"]
        review.replied_at = timezone.now() if review.reply else None
        review.save(update_fields=["reply", "replied_at"])
        return Response(ReviewSerializer(review).data)


class PlatformReviewViewSet(viewsets.ModelViewSet):
    """Moderation. Only the platform can hide a review, and it is audited.

    Deliberately not the venue's power: a venue that could delete bad reviews
    would make every good one worthless.
    """

    permission_classes = [IsPlatformAdmin]
    serializer_class = ReviewSerializer
    http_method_names = ["get", "patch", "delete", "post", "head", "options"]

    def get_queryset(self):
        qs = Review.objects.select_related("venue", "author", "booking__court")
        params = self.request.query_params
        if state := params.get("status"):
            qs = qs.filter(status=state)
        if venue := params.get("venue"):
            qs = qs.filter(venue_id=venue)
        if params.get("flagged") == "true":
            qs = qs.filter(rating__lte=2)
        return qs

    def perform_destroy(self, instance):
        record(self.request, "review.delete", instance, venue=instance.venue)
        instance.delete()

    @action(detail=True, methods=["post"])
    def hide(self, request, pk=None):
        review = self.get_object()
        s = HideSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        review.status = ReviewStatus.HIDDEN
        review.hidden_reason = s.validated_data.get("reason", "")
        review.save(update_fields=["status", "hidden_reason"])
        record(request, "review.hide", review, venue=review.venue)
        return Response(ReviewSerializer(review).data)

    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        review = self.get_object()
        review.status = ReviewStatus.PUBLISHED
        review.hidden_reason = ""
        review.save(update_fields=["status", "hidden_reason"])
        record(request, "review.publish", review, venue=review.venue)
        return Response(ReviewSerializer(review).data)
