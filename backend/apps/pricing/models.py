from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models


class Holiday(models.Model):
    """A date this venue charges holiday rates on.

    Per venue rather than a shared national calendar: Nepali public holidays move
    each year and venues disagree about which ones they surcharge.
    """

    venue = models.ForeignKey("venues.Venue", on_delete=models.CASCADE, related_name="holidays")
    date = models.DateField()
    name = models.CharField(max_length=80, blank=True)

    class Meta:
        ordering = ("date",)
        constraints = [
            models.UniqueConstraint(fields=["venue", "date"], name="one_holiday_per_venue_date")
        ]

    def __str__(self):
        return f"{self.name or 'Holiday'} {self.date}"


class RuleKind(models.TextChoices):
    BASE = "base", "Base price"
    SURCHARGE = "surcharge", "Surcharge"
    OVERRIDE = "override", "Fixed price"


# Kinds that carry an hourly rate in `amount` rather than a multiplier.
RATE_KINDS = (RuleKind.BASE, RuleKind.OVERRIDE)


class AppliesOn(models.TextChoices):
    ALWAYS = "always", "Every day"
    WEEKDAYS = "weekdays", "Chosen days"
    HOLIDAY = "holiday", "Public holidays"


class PriceRule(models.Model):
    """One pricing bracket.

    Three kinds:

    - `base` sets the hourly rate for a time window, e.g. 1000 in the day and
      1500 in the evening. The most specific matching base rule wins.
    - `surcharge` multiplies whatever the base resolved to, e.g. 2x on public
      holidays. Every matching surcharge applies, and they stack.
    - `override` is a fixed hourly rate that replaces the base *and* skips every
      surcharge. For the venue that says "Dashain is 2500 an hour, full stop"
      rather than reasoning about multiples of a normal day.

    That split lets "1500 in the evening, doubled on a holiday" be two rules
    instead of one row per combination, while still allowing a flat number when
    the venue would rather not do arithmetic.
    """

    venue = models.ForeignKey("venues.Venue", on_delete=models.CASCADE, related_name="price_rules")
    # Null means every court at the venue.
    court = models.ForeignKey(
        "venues.Court", on_delete=models.CASCADE, null=True, blank=True, related_name="price_rules"
    )
    name = models.CharField(max_length=60, blank=True)
    kind = models.CharField(max_length=10, choices=RuleKind.choices, default=RuleKind.BASE)
    applies_on = models.CharField(
        max_length=10, choices=AppliesOn.choices, default=AppliesOn.ALWAYS
    )
    # 0 = Monday. Only read when applies_on is "weekdays".
    weekdays = models.JSONField(default=list, blank=True)
    # Null means all day. A window is matched against the slot's start time.
    starts_at = models.TimeField(null=True, blank=True)
    ends_at = models.TimeField(null=True, blank=True)

    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Hourly rate, for base and fixed-price rules.",
    )
    multiplier = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Multiplies the base, for surcharge rules. 2 doubles it.",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("venue", "kind", "starts_at")

    def __str__(self):
        return self.name or f"{self.get_kind_display()} at {self.venue}"

    def clean(self):
        errors = {}

        if self.kind in RATE_KINDS and self.amount is None:
            errors["amount"] = (
                "A fixed price needs an hourly rate."
                if self.kind == RuleKind.OVERRIDE
                else "A base rule needs an hourly rate."
            )
        if self.kind == RuleKind.SURCHARGE and self.multiplier is None:
            errors["multiplier"] = "A surcharge needs a multiplier."

        if self.applies_on == AppliesOn.WEEKDAYS:
            days = self.weekdays or []
            if not days:
                errors["weekdays"] = "Pick at least one day."
            elif not all(isinstance(d, int) and 0 <= d <= 6 for d in days):
                errors["weekdays"] = "Days must be numbers from 0 (Monday) to 6."

        if bool(self.starts_at) != bool(self.ends_at):
            errors["ends_at"] = "Set both a start and an end time, or neither."
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            errors["ends_at"] = "The window must end after it starts."

        if self.court_id and self.court.venue_id != self.venue_id:
            errors["court"] = "That court belongs to a different venue."

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def matches(self, local_start, is_holiday):
        """Does this rule apply to a slot starting at `local_start`?"""
        if not self.is_active:
            return False

        if self.applies_on == AppliesOn.HOLIDAY and not is_holiday:
            return False
        if self.applies_on == AppliesOn.WEEKDAYS and local_start.weekday() not in (
            self.weekdays or []
        ):
            return False

        if self.starts_at and not (self.starts_at <= local_start.time() < self.ends_at):
            return False

        return True

    @property
    def specificity(self):
        """Higher wins when two base rules both match.

        A rule for one court beats a venue-wide one; a holiday or weekday rule
        beats an everyday one; a timed window beats all-day.
        """
        score = 0
        if self.court_id:
            score += 4
        if self.applies_on == AppliesOn.HOLIDAY:
            score += 2
        elif self.applies_on == AppliesOn.WEEKDAYS:
            score += 1
        if self.starts_at:
            score += 1
        return score


# Payment lives in its own module for readability, re-exported so Django
# discovers it as part of this app.
from .payments import Method, Payment  # noqa: E402,F401
