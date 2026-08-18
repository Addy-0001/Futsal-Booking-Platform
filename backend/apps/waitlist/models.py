"""A queue for a slot somebody else already has.

An entry reserves nothing. It is a standing request to be told the moment the
slot frees up, and whoever books first gets it.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class WaitStatus(models.TextChoices):
    WAITING = "waiting", "Waiting"
    NOTIFIED = "notified", "Told it is free"
    BOOKED = "booked", "Booked it"
    EXPIRED = "expired", "The slot passed"
    LEFT = "left", "Left the queue"


OPEN_STATUSES = (WaitStatus.WAITING, WaitStatus.NOTIFIED)


class WaitlistEntry(models.Model):
    """One player waiting on one slot.

    Kept as an exact window rather than a pointer to the booking in the way:
    that booking may be cancelled, split, or moved, and the player still wants
    the same hour on the same pitch.
    """

    court = models.ForeignKey(
        "venues.Court", on_delete=models.CASCADE, related_name="waitlist"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="waitlist"
    )
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    status = models.CharField(
        max_length=10, choices=WaitStatus.choices, default=WaitStatus.WAITING
    )
    notified_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("start_at", "created_at")
        indexes = [models.Index(fields=["court", "start_at", "status"])]
        constraints = [
            models.UniqueConstraint(
                fields=["court", "user", "start_at"], name="unique_wait_per_slot"
            )
        ]

    def __str__(self):
        return f"{self.user} waiting on {self.court} {self.start_at:%d %b %H:%M}"

    def clean(self):
        if self.start_at and self.end_at and self.end_at <= self.start_at:
            raise ValidationError({"end_at": "End time must be after the start time."})

    @property
    def is_open(self):
        return self.status in OPEN_STATUSES

    @property
    def venue(self):
        return self.court.venue
