"""What players thought of a venue, tied to a game they actually played.

A review requires a booking that has been played. That single rule is what
separates this from an open comment box: nobody can rate a venue they have never
been to, and nobody can rate the same game twice.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Count
from django.utils import timezone

# Scored out of five, the scale everyone already understands.
SCORE = [MinValueValidator(1), MaxValueValidator(5)]

# Bookings old enough to have been played, but recent enough to remember.
REVIEW_WINDOW_DAYS = 30


class ReviewStatus(models.TextChoices):
    PUBLISHED = "published", "Published"
    HIDDEN = "hidden", "Hidden by the platform"


class Review(models.Model):
    """One player's verdict on one game.

    The three aspect scores are the things players in Kathmandu actually
    complain about: the surface, the lights, and the changing rooms.
    """

    booking = models.OneToOneField(
        "bookings.Booking", on_delete=models.CASCADE, related_name="review"
    )
    venue = models.ForeignKey(
        "venues.Venue", on_delete=models.CASCADE, related_name="reviews"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews"
    )

    rating = models.PositiveSmallIntegerField(validators=SCORE)
    court_quality = models.PositiveSmallIntegerField(null=True, blank=True, validators=SCORE)
    lighting = models.PositiveSmallIntegerField(null=True, blank=True, validators=SCORE)
    facilities = models.PositiveSmallIntegerField(null=True, blank=True, validators=SCORE)

    comment = models.TextField(blank=True, max_length=1000)

    status = models.CharField(
        max_length=10, choices=ReviewStatus.choices, default=ReviewStatus.PUBLISHED
    )
    hidden_reason = models.CharField(max_length=200, blank=True)

    # The venue's answer, shown under the review. One reply, not a thread: a
    # public argument between a venue and a player helps nobody.
    reply = models.TextField(blank=True, max_length=1000)
    replied_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["venue", "status"])]

    def __str__(self):
        return f"{self.rating}/5 for {self.venue} by {self.author}"

    def clean(self):
        if self.booking_id and self.booking.court.venue_id != self.venue_id:
            raise ValidationError({"venue": "That booking is not at this venue."})

    @property
    def is_public(self):
        return self.status == ReviewStatus.PUBLISHED

    @property
    def author_name(self):
        """First name only. A full name against a complaint is more exposure
        than someone signed up for."""
        full = (self.author.full_name or "").strip()
        return full.split()[0] if full else "A player"


def venue_rating(venue):
    """Average and count over published reviews. Computed, never stored.

    Storing it would mean a reconciliation step every time one is hidden.
    """
    stats = Review.objects.filter(venue=venue, status=ReviewStatus.PUBLISHED).aggregate(
        average=Avg("rating"),
        count=Count("id"),
        court=Avg("court_quality"),
        lighting=Avg("lighting"),
        facilities=Avg("facilities"),
    )
    return {
        "average": round(stats["average"], 1) if stats["average"] else None,
        "count": stats["count"],
        "court_quality": round(stats["court"], 1) if stats["court"] else None,
        "lighting": round(stats["lighting"], 1) if stats["lighting"] else None,
        "facilities": round(stats["facilities"], 1) if stats["facilities"] else None,
    }


def reviewable_bookings(user):
    """Games this player could still review: played, theirs, and not yet rated."""
    from apps.bookings.models import Booking, Status as BookingStatus

    cutoff = timezone.now() - timezone.timedelta(days=REVIEW_WINDOW_DAYS)
    return (
        Booking.objects.filter(
            user=user,
            end_at__lte=timezone.now(),
            end_at__gte=cutoff,
            status__in=(BookingStatus.CONFIRMED, BookingStatus.COMPLETED),
            review__isnull=True,
        )
        .select_related("court__venue")
        .order_by("-end_at")
    )
