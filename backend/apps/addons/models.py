"""Things a venue sells alongside the pitch: bibs, boots, water, cola.

Deliberately a catalogue, not an inventory. An add-on carries a price and
nothing else, and ordering one checks no stock. See the note on `AddOn`.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models


class AddOn(models.Model):
    """One thing a venue sells, at one price per unit.

    ponytail: no stock tracking. Ordering never checks how many the venue owns,
    so twelve bibs can be promised to two games at seven o'clock and nobody
    finds out until the counter. Upgrade path when that bites: a `quantity`
    field plus a check against lines on overlapping bookings, which is the same
    shape as the court conflict query in `apps/bookings/services.py`.
    """

    venue = models.ForeignKey(
        "venues.Venue", on_delete=models.CASCADE, related_name="addons"
    )
    # Null means every sport. Bibs belong on a futsal booking, not a badminton one.
    sport = models.ForeignKey(
        "venues.Sport", on_delete=models.CASCADE, null=True, blank=True, related_name="addons"
    )
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=200, blank=True)
    # Charged once per booking, however long the game runs. A set of bibs costs
    # what it costs whether they are used for one hour or two.
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Per unit, charged once per booking.",
    )
    # What one unit is, for the label: "per set", "per pair", "per bottle".
    unit = models.CharField(max_length=24, blank=True)
    max_per_booking = models.PositiveSmallIntegerField(
        default=20, help_text="Stops a typo ordering two hundred bibs."
    )
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("sort_order", "name")
        constraints = [
            models.UniqueConstraint(
                fields=["venue", "name"], name="unique_addon_name_per_venue"
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.venue})"

    def clean(self):
        if self.max_per_booking < 1:
            raise ValidationError({"max_per_booking": "Allow at least one."})
        if self.sport_id and self.venue_id:
            if not self.venue.courts.filter(sport_id=self.sport_id).exists():
                raise ValidationError(
                    {"sport": "This venue has no courts for that sport."}
                )

    @property
    def label(self):
        return f"{self.name} ({self.unit})" if self.unit else self.name


class BookingAddOn(models.Model):
    """One line on a booking's order.

    The name and price are copied in, like the booking's own price: re-reading
    the catalogue later would silently rewrite what somebody was charged.
    """

    booking = models.ForeignKey(
        "bookings.Booking", on_delete=models.CASCADE, related_name="addon_lines"
    )
    addon = models.ForeignKey(AddOn, on_delete=models.PROTECT, related_name="lines")
    quantity = models.PositiveSmallIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    name_at_time = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("addon__sort_order", "name_at_time")
        constraints = [
            models.UniqueConstraint(
                fields=["booking", "addon"], name="unique_addon_per_booking"
            )
        ]

    def __str__(self):
        return f"{self.quantity} x {self.name_at_time}"

    def clean(self):
        if self.quantity < 1:
            raise ValidationError({"quantity": "Order at least one, or remove the line."})

    @property
    def line_total(self):
        return self.unit_price * self.quantity
