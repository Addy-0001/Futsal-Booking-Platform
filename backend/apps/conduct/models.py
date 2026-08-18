"""Flags and bans a venue keeps on a phone number.

Keyed on the **phone number**, not the account. A player who no-shows three
times and makes a new account is the same person with the same number, and the
venue's walk-in bookings have a number but no account at all.

Scoped to one venue by design. One venue's dispute is not grounds for locking
someone out of every pitch in the valley; only the platform can do that.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Severity(models.TextChoices):
    # A note on the file. Booking still works; staff simply see it.
    FLAG = "flag", "Flagged"
    # Cannot book. Expires on its own unless it has no end date.
    BAN = "ban", "Banned"


class Reason(models.TextChoices):
    NO_SHOW = "no_show", "Repeated no-shows"
    DAMAGE = "damage", "Damage to property"
    UNPAID = "unpaid", "Left without paying"
    BEHAVIOUR = "behaviour", "Behaviour"
    OTHER = "other", "Other"


class ConductRecord(models.Model):
    """One venue's standing on one phone number.

    Null `venue` means the platform imposed it and it applies everywhere. That is
    the only way a ban crosses venues.
    """

    venue = models.ForeignKey(
        "venues.Venue",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="conduct_records",
    )
    phone = models.CharField(max_length=20, db_index=True)
    severity = models.CharField(
        max_length=6, choices=Severity.choices, default=Severity.FLAG
    )
    reason = models.CharField(max_length=12, choices=Reason.choices, default=Reason.OTHER)
    note = models.CharField(max_length=300, blank=True)

    # Null means until somebody lifts it. A permanent ban should be a decision,
    # not the default that happens when a field is left blank, so the API asks
    # for a length and only the platform may set none.
    expires_at = models.DateTimeField(null=True, blank=True)

    lifted_at = models.DateTimeField(null=True, blank=True)
    lifted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="conduct_lifted",
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="conduct_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["phone", "severity"])]

    def __str__(self):
        where = self.venue.name if self.venue_id else "platform-wide"
        return f"{self.get_severity_display()} {self.phone} ({where})"

    def clean(self):
        if self.expires_at and self.expires_at <= timezone.now():
            raise ValidationError({"expires_at": "Pick a time in the future."})

    @property
    def is_expired(self):
        return bool(self.expires_at and self.expires_at <= timezone.now())

    @property
    def is_active(self):
        return self.lifted_at is None and not self.is_expired

    @property
    def blocks_booking(self):
        return self.is_active and self.severity == Severity.BAN

    @property
    def scope(self):
        return "platform" if self.venue_id is None else "venue"
