from django.conf import settings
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
    # Negative means a refund. One ledger for money in and money out beats two
    # tables that have to be reconciled against each other.
    amount = models.DecimalField(max_digits=10, decimal_places=2)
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
        kind = "Refund" if self.amount < 0 else "Payment"
        return f"{kind} Rs. {abs(self.amount)} on booking {self.booking_id}"

    @property
    def is_refund(self):
        return self.amount < 0
