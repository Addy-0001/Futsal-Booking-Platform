from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class JoinPolicy(models.TextChoices):
    INSTANT = "instant", "Anyone can join"
    APPROVAL = "approval", "The host approves each player"


class ListingStatus(models.TextChoices):
    OPEN = "open", "Looking for players"
    FULL = "full", "Full"
    CLOSED = "closed", "Closed by the host"
    EXPIRED = "expired", "Kicked off already"


class SkillLevel(models.TextChoices):
    ANY = "any", "Any level"
    CASUAL = "casual", "Casual"
    INTERMEDIATE = "intermediate", "Intermediate"
    COMPETITIVE = "competitive", "Competitive"


class GameListing(models.Model):
    """A game looking for players.

    Deliberately standalone: it reserves no court and holds no booking. The venue
    is named for discovery only, so a host can post before, after, or without ever
    booking anything. Nothing here verifies the slot actually exists.
    """

    host = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="game_listings"
    )
    sport = models.ForeignKey("venues.Sport", on_delete=models.PROTECT, related_name="+")
    title = models.CharField(max_length=140)
    # Either a venue we know about, or free text for somewhere we do not.
    venue = models.ForeignKey(
        "venues.Venue",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="game_listings",
    )
    area = models.CharField(
        max_length=120, blank=True, help_text="Used when the venue is not on Booksal."
    )
    starts_at = models.DateTimeField()
    duration_minutes = models.PositiveSmallIntegerField(default=60)

    spots_needed = models.PositiveSmallIntegerField(default=1)
    level = models.CharField(max_length=14, choices=SkillLevel.choices, default=SkillLevel.ANY)
    cost_per_head = models.DecimalField(
        max_digits=8, decimal_places=2, default=Decimal("0.00")
    )
    notes = models.TextField(blank=True)

    join_policy = models.CharField(
        max_length=10, choices=JoinPolicy.choices, default=JoinPolicy.INSTANT
    )
    status = models.CharField(
        max_length=8, choices=ListingStatus.choices, default=ListingStatus.OPEN
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("starts_at",)
        indexes = [models.Index(fields=["status", "starts_at"])]

    def __str__(self):
        return self.title

    def clean(self):
        if not self.venue_id and not self.area:
            raise ValidationError(
                {"area": "Say where the game is, either a venue or an area."}
            )
        if self.spots_needed < 1:
            raise ValidationError({"spots_needed": "Ask for at least one player."})

    @property
    def where(self):
        return self.venue.name if self.venue_id else self.area

    @property
    def spots_taken(self):
        return self.joins.filter(status=JoinStatus.JOINED).count()

    @property
    def spots_left(self):
        return max(self.spots_needed - self.spots_taken, 0)

    @property
    def has_started(self):
        return timezone.now() >= self.starts_at

    @property
    def is_joinable(self):
        return self.status == ListingStatus.OPEN and not self.has_started

    def refresh_status(self):
        """Keep status honest without anyone having to remember to.

        Called after every join change and by the sweeper.
        """
        if self.status in (ListingStatus.CLOSED, ListingStatus.EXPIRED):
            return self.status

        if self.has_started:
            new = ListingStatus.EXPIRED
        elif self.spots_left == 0:
            new = ListingStatus.FULL
        else:
            new = ListingStatus.OPEN

        if new != self.status:
            self.status = new
            self.save(update_fields=["status"])
        return self.status


class JoinStatus(models.TextChoices):
    PENDING = "pending", "Waiting for the host"
    JOINED = "joined", "In"
    DECLINED = "declined", "Declined"
    WITHDRAWN = "withdrawn", "Pulled out"
    REMOVED = "removed", "Removed by the host"


class GameJoin(models.Model):
    """One player against one game."""

    listing = models.ForeignKey(
        GameListing, on_delete=models.CASCADE, related_name="joins"
    )
    player = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="game_joins"
    )
    status = models.CharField(
        max_length=10, choices=JoinStatus.choices, default=JoinStatus.JOINED
    )
    message = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at",)
        constraints = [
            # One row per player per game. Rejoining reuses the same row rather
            # than stacking duplicates.
            models.UniqueConstraint(
                fields=["listing", "player"], name="one_join_per_player_per_listing"
            )
        ]

    def __str__(self):
        return f"{self.player} -> {self.listing}"


class FreeAgent(models.Model):
    """A player advertising themselves, so hosts can go looking.

    The other half of the board: without this, a solo player with no game to join
    has nothing to do.
    """

    player = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="free_agent"
    )
    sports = models.ManyToManyField("venues.Sport", related_name="free_agents")
    areas = models.CharField(
        max_length=200, help_text="Where you can get to. Bhaktapur, Koteshwor, and so on."
    )
    availability = models.CharField(
        max_length=200, help_text="When you are free. Tuesday and Thursday evenings."
    )
    position = models.CharField(max_length=60, blank=True)
    level = models.CharField(max_length=14, choices=SkillLevel.choices, default=SkillLevel.ANY)
    note = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-updated_at",)

    def __str__(self):
        return f"{self.player} available in {self.areas}"
