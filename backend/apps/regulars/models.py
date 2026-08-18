"""Standing weekly slots.

A regular is an arrangement, not a booking: "Wednesdays, 7 to 8, until further
notice". The actual court time is held by ordinary Booking rows created a few
weeks at a time, so the conflict engine remains the only authority on whether a
pitch is free.
"""

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

WEEKDAYS = (
    (0, "Monday"),
    (1, "Tuesday"),
    (2, "Wednesday"),
    (3, "Thursday"),
    (4, "Friday"),
    (5, "Saturday"),
    (6, "Sunday"),
)


class RegularStatus(models.TextChoices):
    PENDING = "pending", "Waiting for the venue"
    ACTIVE = "active", "Running"
    REJECTED = "rejected", "Declined"
    ENDED = "ended", "Ended"


class RegularBooking(models.Model):
    """One player's standing weekly slot at one court."""

    court = models.ForeignKey(
        "venues.Court", on_delete=models.CASCADE, related_name="regulars"
    )
    # Null when the venue set the arrangement up for someone without an account.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="regulars",
    )
    guest_name = models.CharField(max_length=120, blank=True)
    guest_phone = models.CharField(max_length=20, blank=True)

    weekday = models.PositiveSmallIntegerField(choices=WEEKDAYS)
    start_time = models.TimeField()
    end_time = models.TimeField()

    starts_on = models.DateField(help_text="The regular runs from this date onward.")
    status = models.CharField(
        max_length=10, choices=RegularStatus.choices, default=RegularStatus.PENDING
    )

    # A negotiated per-week price. Null means each week is priced by the normal
    # rules, which is what happens unless the venue says otherwise.
    rate = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    message = models.CharField(max_length=300, blank=True, help_text="From the player.")
    decision_note = models.CharField(max_length=300, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="regulars_decided",
    )
    decided_at = models.DateTimeField(null=True, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="regulars_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("weekday", "start_time")
        indexes = [models.Index(fields=["court", "status"])]

    def __str__(self):
        return f"{self.who}: {self.get_weekday_display()} {self.start_time:%H:%M} at {self.court}"

    def clean(self):
        errors = {}
        if self.end_time and self.start_time and self.end_time <= self.start_time:
            errors["end_time"] = "The end time must be after the start time."
        if not (self.user_id or self.guest_phone):
            errors["guest_phone"] = "Say who the regular is for."
        if errors:
            raise ValidationError(errors)

    @property
    def who(self):
        if self.user_id:
            return self.user.full_name or self.user.phone
        return self.guest_name or "Walk-in"

    @property
    def phone(self):
        return self.user.phone if self.user_id else self.guest_phone

    @property
    def venue(self):
        return self.court.venue

    @property
    def is_live(self):
        return self.status == RegularStatus.ACTIVE

    @property
    def weekly_price(self):
        """What one week costs, when the venue has fixed it. Null means normal rates."""
        return self.rate

    @property
    def skipped_count(self):
        return self.weeks.exclude(skipped_reason="").count()


class RegularWeek(models.Model):
    """One week of a regular: either the booking that holds it, or why it does not.

    Skipped weeks are recorded rather than retried. Once a player has been told
    there is no pitch on the 14th, silently giving it back later is worse than
    leaving it to the venue to arrange.
    """

    regular = models.ForeignKey(
        RegularBooking, on_delete=models.CASCADE, related_name="weeks"
    )
    on_date = models.DateField()
    booking = models.OneToOneField(
        "bookings.Booking",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="regular_week",
    )
    skipped_reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("on_date",)
        constraints = [
            models.UniqueConstraint(
                fields=["regular", "on_date"], name="unique_week_per_regular"
            )
        ]

    def __str__(self):
        return f"{self.regular_id} {self.on_date}"

    @property
    def is_skipped(self):
        return bool(self.skipped_reason)

    @property
    def price(self):
        return self.booking.price if self.booking_id else Decimal("0.00")
