from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Method(models.TextChoices):
    CASH = "cash", "Cash"
    ESEWA = "esewa", "eSewa"
    KHALTI = "khalti", "Khalti"
    BANK = "bank", "Bank transfer"
    OTHER = "other", "Other"


class Payment(models.Model):
    """Money the venue actually received, recorded by staff.

    Booksal is not a payment aggregator, so nothing here talks to a gateway.
    These rows are a ledger of what staff say they took, which is what makes
    end-of-day cash-up possible.
    """

    booking = models.ForeignKey(
        "bookings.Booking", on_delete=models.CASCADE, related_name="payments"
    )
    amount = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    method = models.CharField(max_length=10, choices=Method.choices, default=Method.CASH)
    # True when this is the advance taken to hold the slot, rather than
    # settlement after the game.
    is_advance = models.BooleanField(default=False)
    note = models.CharField(max_length=200, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-recorded_at",)
        indexes = [models.Index(fields=["booking"])]

    def __str__(self):
        return f"Rs. {self.amount} for booking {self.booking_id}"
