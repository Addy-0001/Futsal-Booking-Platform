from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class EntryReason(models.TextChoices):
    BOOKING = "booking", "Commission on a booking"
    REVERSAL = "reversal", "Reversed, booking cancelled"
    ADJUSTMENT = "adjustment", "Manual adjustment"


class CommissionEntry(models.Model):
    """One line of what a venue owes the platform.

    Positive means the venue owes; negative is a credit back to them. Rate and
    basis are snapshotted, so renegotiating a venue's percentage never rewrites
    what they already owed.

    Only bookings made away from the venue earn commission. A booking taken at
    the counter is the venue's own trade and is not charged.
    """

    venue = models.ForeignKey(
        "venues.Venue", on_delete=models.CASCADE, related_name="commission_entries"
    )
    booking = models.ForeignKey(
        "bookings.Booking",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="commission_entries",
    )
    reason = models.CharField(
        max_length=12, choices=EntryReason.choices, default=EntryReason.BOOKING
    )
    # What the booking was worth when the commission was calculated.
    basis_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    rate_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    note = models.CharField(max_length=200, blank=True)
    settlement = models.ForeignKey(
        "billing.Settlement",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="entries",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["venue", "-created_at"]),
            models.Index(fields=["settlement"]),
        ]
        constraints = [
            # A booking earns commission once. The reversal is a separate row,
            # so this stops a double charge if creation is ever retried.
            models.UniqueConstraint(
                fields=["booking"],
                condition=models.Q(reason="booking"),
                name="one_commission_per_booking",
            )
        ]

    def __str__(self):
        return f"{self.venue} owes Rs. {self.amount} ({self.reason})"

    @property
    def is_settled(self):
        return self.settlement_id is not None


class SettlementStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    ISSUED = "issued", "Issued"
    PAID = "paid", "Paid"
    VOID = "void", "Void"


class Settlement(models.Model):
    """An invoice from the platform to a venue, covering a period of entries.

    Without this, a venue's payable only ever grows: there would be no way to say
    "this much was invoiced and paid".
    """

    venue = models.ForeignKey(
        "venues.Venue", on_delete=models.PROTECT, related_name="settlements"
    )
    period_start = models.DateField()
    period_end = models.DateField()
    total = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(
        max_length=8, choices=SettlementStatus.choices, default=SettlementStatus.DRAFT
    )
    reference = models.CharField(max_length=40, blank=True)
    note = models.CharField(max_length=200, blank=True)
    issued_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-period_end", "venue__name")

    def __str__(self):
        return f"{self.venue} {self.period_start} to {self.period_end}: Rs. {self.total}"

    def recalculate(self):
        """Total is the sum of its entries, never typed by hand."""
        total = self.entries.aggregate(t=models.Sum("amount"))["t"] or Decimal("0.00")
        if total != self.total:
            self.total = total
            self.save(update_fields=["total"])
        return self.total

    def mark_paid(self, reference=""):
        self.status = SettlementStatus.PAID
        self.paid_at = timezone.now()
        if reference:
            self.reference = reference
        self.save(update_fields=["status", "paid_at", "reference"])

    def void(self):
        """Release the entries so they can be invoiced again."""
        self.entries.update(settlement=None)
        self.status = SettlementStatus.VOID
        self.total = Decimal("0.00")
        self.save(update_fields=["status", "total"])


def default_commission():
    return Decimal(str(getattr(settings, "PLATFORM_COMMISSION_PERCENT", 10)))


class CommissionRateMixin:
    """Documentation anchor for the field added to Venue.

    `commission_percent` lives on Venue so a negotiated rate travels with the
    venue and shows up wherever the venue does.
    """

    RATE_VALIDATORS = [MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))]
