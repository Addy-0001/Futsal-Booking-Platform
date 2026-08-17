from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Status(models.TextChoices):
    CONFIRMED = "confirmed", "Confirmed"
    CANCELLED = "cancelled", "Cancelled"
    COMPLETED = "completed", "Completed"
    NO_SHOW = "no_show", "No show"


# Only these hold a slot. A cancelled booking frees its time immediately.
BLOCKING_STATUSES = (Status.CONFIRMED, Status.COMPLETED, Status.NO_SHOW)


class Source(models.TextChoices):
    ONLINE = "online", "Booked online"
    COUNTER = "counter", "Booked at the venue"


class TimeRange(models.Model):
    """Shared start/end behaviour for anything that occupies a court."""

    start_at = models.DateTimeField()
    end_at = models.DateTimeField()

    class Meta:
        abstract = True

    def clean(self):
        if self.start_at and self.end_at and self.end_at <= self.start_at:
            raise ValidationError({"end_at": "End time must be after the start time."})


class Booking(TimeRange):
    court = models.ForeignKey("venues.Court", on_delete=models.PROTECT, related_name="bookings")
    # Null for a walk-in the venue recorded without an account.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="bookings",
    )
    guest_name = models.CharField(max_length=120, blank=True)
    guest_phone = models.CharField(max_length=20, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.CONFIRMED)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.ONLINE)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="bookings_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("start_at",)
        indexes = [models.Index(fields=["court", "start_at", "end_at"])]

    def __str__(self):
        return f"{self.court} {self.start_at:%Y-%m-%d %H:%M} {self.who}"

    @property
    def who(self):
        if self.user_id:
            return self.user.full_name or self.user.phone
        return self.guest_name or "Walk-in"

    @property
    def is_blocking(self):
        return self.status in BLOCKING_STATUSES

    def cancel(self):
        self.status = Status.CANCELLED
        self.cancelled_at = timezone.now()
        self.save(update_fields=["status", "cancelled_at"])


class BlockedSlot(TimeRange):
    """Time a venue takes off the market: maintenance, a tournament, a holiday."""

    court = models.ForeignKey("venues.Court", on_delete=models.CASCADE, related_name="blocks")
    reason = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("start_at",)
        indexes = [models.Index(fields=["court", "start_at", "end_at"])]

    def __str__(self):
        return f"Blocked {self.court} {self.start_at:%Y-%m-%d %H:%M}"
