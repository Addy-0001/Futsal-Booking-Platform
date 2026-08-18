from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.venues.models import unique_slug


class Format(models.TextChoices):
    KNOCKOUT = "knockout", "Knockout"
    LEAGUE = "league", "League"
    GROUPS = "groups", "Groups then knockout"


class TournamentStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    OPEN = "open", "Open for entries"
    CLOSED = "closed", "Entries closed"
    RUNNING = "running", "Running"
    FINISHED = "finished", "Finished"
    CANCELLED = "cancelled", "Cancelled"


class Tournament(models.Model):
    """A venue's own competition.

    Fixtures hold real court time, so a tournament is not just a listing: once
    scheduled, its matches occupy the pitch like any other booking.
    """

    venue = models.ForeignKey(
        "venues.Venue", on_delete=models.CASCADE, related_name="tournaments"
    )
    sport = models.ForeignKey("venues.Sport", on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=140)
    slug = models.SlugField(max_length=160, unique=True, blank=True)
    format = models.CharField(max_length=10, choices=Format.choices, default=Format.KNOCKOUT)
    status = models.CharField(
        max_length=10, choices=TournamentStatus.choices, default=TournamentStatus.DRAFT
    )
    description = models.TextField(blank=True)

    starts_on = models.DateField()
    ends_on = models.DateField(null=True, blank=True)
    registration_closes_on = models.DateField(null=True, blank=True)

    entry_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    max_teams = models.PositiveSmallIntegerField(default=8)
    # How long one match occupies a court. Drives the auto-scheduler.
    match_minutes = models.PositiveSmallIntegerField(default=60)
    # League and group stage: how many times each pair meets.
    rounds = models.PositiveSmallIntegerField(default=1)

    # Groups format only.
    group_count = models.PositiveSmallIntegerField(default=2)
    qualifiers_per_group = models.PositiveSmallIntegerField(default=2)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-starts_on", "name")

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(Tournament, self.name, self)
        super().save(*args, **kwargs)

    def clean(self):
        errors = {}
        if self.ends_on and self.ends_on < self.starts_on:
            errors["ends_on"] = "The tournament cannot end before it starts."
        if self.registration_closes_on and self.registration_closes_on > self.starts_on:
            errors["registration_closes_on"] = (
                "Entries must close on or before the first day."
            )
        if self.max_teams < 2:
            errors["max_teams"] = "A tournament needs at least two teams."
        if self.format == Format.KNOCKOUT and self.rounds != 1:
            errors["rounds"] = "A knockout is played once through."
        if self.format == Format.GROUPS:
            if self.group_count < 2:
                errors["group_count"] = "Use at least two groups, or run a plain league."
            if self.group_count > 26:
                errors["group_count"] = "Groups are lettered A to Z, so 26 is the limit."
            if self.qualifiers_per_group < 1:
                errors["qualifiers_per_group"] = "At least one team must come out of a group."
            if self.group_count * self.qualifiers_per_group < 2:
                errors["qualifiers_per_group"] = (
                    "That leaves too few teams to hold a knockout."
                )
            # Every group needs two teams to have a fixture at all.
            if self.max_teams < self.group_count * 2:
                errors["max_teams"] = (
                    f"{self.group_count} groups need room for at least "
                    f"{self.group_count * 2} teams."
                )
        if errors:
            raise ValidationError(errors)

    @property
    def accepted_teams(self):
        return self.teams.filter(status=TeamStatus.ACCEPTED).order_by("seed", "created_at")

    @property
    def is_open_for_entries(self):
        if self.status != TournamentStatus.OPEN:
            return False
        if self.registration_closes_on and timezone.localdate() > self.registration_closes_on:
            return False
        return self.accepted_teams.count() + self.teams.filter(
            status=TeamStatus.PENDING
        ).count() < self.max_teams

    @property
    def fee_collected(self):
        from django.db.models import Sum

        return self.teams.aggregate(t=Sum("amount_paid"))["t"] or Decimal("0.00")

    @property
    def fee_expected(self):
        return self.entry_fee * self.accepted_teams.count()


class Group(models.Model):
    """One pool in the group stage. Group A, Group B, and so on."""

    tournament = models.ForeignKey(
        Tournament, on_delete=models.CASCADE, related_name="groups"
    )
    name = models.CharField(max_length=20)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("order", "name")
        constraints = [
            models.UniqueConstraint(
                fields=["tournament", "name"], name="unique_group_name_per_tournament"
            )
        ]

    def __str__(self):
        return f"Group {self.name}"


class TeamStatus(models.TextChoices):
    PENDING = "pending", "Waiting for approval"
    ACCEPTED = "accepted", "Accepted"
    REJECTED = "rejected", "Rejected"
    WITHDRAWN = "withdrawn", "Withdrawn"


class Team(models.Model):
    """An entry. The captain is who the venue actually calls.

    A roster is optional free text: in local futsal one person organises and the
    rest turn up, and a half-filled roster is worse than none.
    """

    tournament = models.ForeignKey(
        Tournament, on_delete=models.CASCADE, related_name="teams"
    )
    name = models.CharField(max_length=120)
    captain_name = models.CharField(max_length=120)
    captain_phone = models.CharField(max_length=20)
    # Set when a Booksal user registered the team themselves.
    registered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tournament_entries",
    )
    roster = models.TextField(blank=True, help_text="Optional. One player per line.")
    status = models.CharField(
        max_length=10, choices=TeamStatus.choices, default=TeamStatus.PENDING
    )
    # Lower seeds meet later. Defaults to registration order.
    seed = models.PositiveSmallIntegerField(default=0)
    # Set by the draw. Null outside the groups format.
    group = models.ForeignKey(
        Group, on_delete=models.SET_NULL, null=True, blank=True, related_name="teams"
    )
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("seed", "created_at")
        constraints = [
            models.UniqueConstraint(
                fields=["tournament", "name"], name="unique_team_name_per_tournament"
            )
        ]

    def __str__(self):
        return self.name

    @property
    def fee_outstanding(self):
        if self.status != TeamStatus.ACCEPTED:
            return Decimal("0.00")
        return max(self.tournament.entry_fee - self.amount_paid, Decimal("0.00"))


class MatchStatus(models.TextChoices):
    SCHEDULED = "scheduled", "Scheduled"
    PLAYED = "played", "Played"
    WALKOVER = "walkover", "Walkover"
    CANCELLED = "cancelled", "Cancelled"


class Match(models.Model):
    """One fixture.

    `booking` is how a match holds court time: it is a real Booking, so the F02
    conflict engine stops anyone booking that pitch, including through the court
    tree. A match with no booking is scheduled but has not claimed a court.
    """

    tournament = models.ForeignKey(
        Tournament, on_delete=models.CASCADE, related_name="matches"
    )
    # 1 is the first round played. For a knockout, the final has the highest number.
    # In the groups format the group matchdays come first and the bracket carries on
    # from there, so the numbering still reads straight through the competition.
    round_number = models.PositiveSmallIntegerField(default=1)
    order = models.PositiveSmallIntegerField(default=0)

    # Set on group-stage fixtures. A match with no group is a knockout tie, which is
    # what tells the two halves of a groups tournament apart.
    group = models.ForeignKey(
        Group, on_delete=models.CASCADE, null=True, blank=True, related_name="matches"
    )

    home = models.ForeignKey(
        Team, on_delete=models.SET_NULL, null=True, blank=True, related_name="home_matches"
    )
    away = models.ForeignKey(
        Team, on_delete=models.SET_NULL, null=True, blank=True, related_name="away_matches"
    )

    # Knockout only: where the winner goes. Null on the final.
    feeds_into = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="fed_by"
    )
    feeds_slot = models.CharField(
        max_length=4, blank=True, choices=[("home", "home"), ("away", "away")]
    )

    booking = models.OneToOneField(
        "bookings.Booking",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="match",
    )
    court = models.ForeignKey(
        "venues.Court", on_delete=models.SET_NULL, null=True, blank=True, related_name="matches"
    )
    starts_at = models.DateTimeField(null=True, blank=True)

    status = models.CharField(
        max_length=10, choices=MatchStatus.choices, default=MatchStatus.SCHEDULED
    )
    home_score = models.PositiveSmallIntegerField(null=True, blank=True)
    away_score = models.PositiveSmallIntegerField(null=True, blank=True)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ("round_number", "order")
        constraints = [
            models.UniqueConstraint(
                fields=["tournament", "round_number", "order"], name="unique_match_slot"
            )
        ]

    def __str__(self):
        return f"R{self.round_number} {self.home or 'TBC'} v {self.away or 'TBC'}"

    @property
    def is_knockout(self):
        """A tie that must produce a winner.

        Group matches and league games can be drawn; anything in a bracket cannot.
        """
        if self.tournament.format == Format.KNOCKOUT:
            return True
        return self.tournament.format == Format.GROUPS and self.group_id is None

    @property
    def is_bye(self):
        """One side is empty, so the other advances without playing."""
        return bool(self.home_id) != bool(self.away_id)

    @property
    def winner(self):
        if self.is_bye:
            return self.home or self.away
        if self.status not in (MatchStatus.PLAYED, MatchStatus.WALKOVER):
            return None
        if self.home_score is None or self.away_score is None:
            return None
        if self.home_score > self.away_score:
            return self.home
        if self.away_score > self.home_score:
            return self.away
        return None  # a draw has no winner; knockouts must be separated

    @property
    def is_draw(self):
        return (
            self.status == MatchStatus.PLAYED
            and self.home_score is not None
            and self.home_score == self.away_score
        )
