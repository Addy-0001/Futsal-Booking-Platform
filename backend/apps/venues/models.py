from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.text import slugify


def unique_slug(model, name, instance=None, field="slug"):
    base = slugify(name) or model.__name__.lower()
    slug, n = base, 2
    qs = model.objects.exclude(pk=instance.pk) if instance and instance.pk else model.objects.all()
    while qs.filter(**{field: slug}).exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


class Sport(models.Model):
    """Futsal, badminton, basketball, and whatever a venue adds next."""

    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=70, unique=True, blank=True)
    # Default booking length for this sport, in minutes. Courts may override.
    default_slot_minutes = models.PositiveSmallIntegerField(default=60)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(Sport, self.name, self)
        super().save(*args, **kwargs)


class Venue(models.Model):
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    city = models.CharField(max_length=80, blank=True)
    address = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    # Used as the per-venue OG image on the public site.
    image = models.ImageField(upload_to="venues/", blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # What the venue asks for up front. Advisory: there is no gateway, so staff
    # record the advance when it actually arrives.
    ADVANCE_TYPES = [
        ("none", "No advance"),
        ("flat", "Fixed amount"),
        ("percent", "Percentage of the total"),
    ]
    advance_type = models.CharField(max_length=8, choices=ADVANCE_TYPES, default="none")
    advance_value = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    # What the platform charges on bookings it sends this venue. Negotiated per
    # venue, so a busy venue can argue its rate down and a new one can be given
    # a discount. Bookings taken at the venue's own counter are never charged.
    commission_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("10.00"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
        help_text="Percent of an online booking's price owed to the platform.",
    )

    # Notifications. Off means this venue's players get no texts at all, which
    # a venue might want while it is still setting up.
    notifications_enabled = models.BooleanField(default=True)
    reminder_hours = models.PositiveSmallIntegerField(
        default=3, help_text="Hours before kickoff to text a reminder. 0 disables it."
    )
    notify_staff_on_booking = models.BooleanField(default=False)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(Venue, self.name, self)
        super().save(*args, **kwargs)

    @property
    def sports(self):
        return Sport.objects.filter(courts__venue=self, courts__is_active=True).distinct()


class OpeningHours(models.Model):
    """When a venue takes bookings. One row per weekday.

    A missing row means closed, so a venue with no rows takes no bookings.
    """

    MONDAY = 0
    WEEKDAYS = [
        (0, "Monday"),
        (1, "Tuesday"),
        (2, "Wednesday"),
        (3, "Thursday"),
        (4, "Friday"),
        (5, "Saturday"),
        (6, "Sunday"),
    ]

    venue = models.ForeignKey(Venue, on_delete=models.CASCADE, related_name="hours")
    weekday = models.PositiveSmallIntegerField(choices=WEEKDAYS)
    opens_at = models.TimeField()
    closes_at = models.TimeField()

    class Meta:
        ordering = ("weekday",)
        constraints = [
            models.UniqueConstraint(fields=["venue", "weekday"], name="one_row_per_weekday"),
            models.CheckConstraint(
                condition=models.Q(closes_at__gt=models.F("opens_at")),
                name="closes_after_opens",
            ),
        ]

    def __str__(self):
        return f"{self.venue} {self.get_weekday_display()} {self.opens_at}-{self.closes_at}"


class Court(models.Model):
    """A bookable surface.

    `parent` models a space that splits. Bhaktapur's 7-a-side pitch is the parent
    of two 5-a-side courts: booking the parent consumes both children, booking a
    child consumes the parent, and the two children are independent of each other.
    """

    venue = models.ForeignKey(Venue, on_delete=models.CASCADE, related_name="courts")
    sport = models.ForeignKey(Sport, on_delete=models.PROTECT, related_name="courts")
    name = models.CharField(max_length=80)
    # Free text, e.g. "5-a-side", "7-a-side", "singles".
    format = models.CharField(max_length=40, blank=True)
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="children"
    )
    slot_minutes = models.PositiveSmallIntegerField(null=True, blank=True)
    # False for things a venue advertises but does not take bookings for, like
    # Dhanyentari's swimming pool.
    is_bookable = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("venue", "sort_order", "name")
        constraints = [
            models.UniqueConstraint(fields=["venue", "name"], name="unique_court_name_per_venue")
        ]

    def __str__(self):
        return f"{self.venue.name} / {self.name}"

    @property
    def booking_minutes(self):
        return self.slot_minutes or self.sport.default_slot_minutes

    def clean(self):
        if self.parent_id:
            if self.parent_id == self.pk:
                raise ValidationError({"parent": "A court cannot be its own parent."})
            if self.parent.venue_id != self.venue_id:
                raise ValidationError({"parent": "Parent court must be at the same venue."})
            # Walk up: a cycle here would make family_ids() loop forever.
            seen, node = {self.pk}, self.parent
            while node:
                if node.pk in seen:
                    raise ValidationError({"parent": "This would create a loop of courts."})
                seen.add(node.pk)
                node = node.parent

    def save(self, *args, **kwargs):
        self.full_clean(exclude=["image"] if hasattr(self, "image") else None)
        super().save(*args, **kwargs)

    def root(self):
        node = self
        while node.parent_id:
            node = node.parent
        return node

    def family_ids(self):
        """Courts whose time this court consumes: itself, ancestors, descendants.

        Siblings are deliberately excluded. Two 5-a-side halves can run at once;
        it is only the shared parent pitch they both block.

        ponytail: walks the tree with one query per level. Court trees are two or
        three deep in practice. If someone builds a deep one, denormalize to a
        materialized path.
        """
        ids = {self.pk}

        node = self.parent
        while node:
            ids.add(node.pk)
            node = node.parent

        stack = list(self.children.all())
        while stack:
            child = stack.pop()
            ids.add(child.pk)
            stack.extend(child.children.all())

        return ids
