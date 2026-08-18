from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum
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

    # Price is snapshotted at booking time. Recomputing later would silently
    # rewrite what a player was quoted whenever a venue edits its rates.
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    price_breakdown = models.JSONField(default=dict, blank=True)
    advance_due = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )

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

    def cancel(self, *, notify=True):
        """Free the slot. `notify=False` still drops the reminder but sends no text,
        for callers cancelling a run of bookings that will announce itself once."""
        self.status = Status.CANCELLED
        self.cancelled_at = timezone.now()
        self.save(update_fields=["status", "cancelled_at"])

        # A cancelled booking earned the platform nothing, so credit the
        # commission back. Every cancel path routes through here.
        from apps.billing.services import reverse_booking_commission

        reverse_booking_commission(self)

        # Tell them, and drop the reminder for a game that is not happening.
        from apps.notifications.services import cancel_reminder, notify_booking_cancelled

        if notify:
            notify_booking_cancelled(self)
        else:
            cancel_reminder(self)

        # The slot just came back on the market. Anyone queueing for it wants to
        # know, and every cancel path routes through here.
        from apps.waitlist.services import slot_freed

        slot_freed(self.court, self.start_at, self.end_at)

    @property
    def amount_paid(self):
        return self.payments.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

    @property
    def addons_total(self):
        """Bibs, boots, water. Outside the commission base on purpose: the
        platform sent the booking, but the kit is the venue's own trade."""
        return sum((line.line_total for line in self.addon_lines.all()), Decimal("0.00"))

    @property
    def total_due(self):
        """Court time plus anything ordered with it. What the counter collects."""
        return (self.price or Decimal("0.00")) + self.addons_total

    @property
    def is_priced(self):
        return self.price is not None or self.addon_lines.exists()

    @property
    def balance(self):
        """What is still owed. Zero when nothing has been priced."""
        if not self.is_priced:
            return Decimal("0.00")
        return max(self.total_due - self.amount_paid, Decimal("0.00"))

    @property
    def payment_status(self):
        """unpaid, partial, or paid. Overpayment still reads as paid."""
        if not self.is_priced:
            return "unpriced"
        paid = self.amount_paid
        if paid <= 0:
            return "unpaid"
        return "paid" if paid >= self.total_due else "partial"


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
