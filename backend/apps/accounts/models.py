from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models

from .validators import normalize_phone, validate_phone


class Perm(models.TextChoices):
    """Per-venue permission codes. Checked by HasVenuePermission."""

    BOOKING_VIEW = "booking.view", "View bookings"
    BOOKING_CREATE = "booking.create", "Create bookings"
    BOOKING_CANCEL = "booking.cancel", "Cancel bookings"
    SLOT_MANAGE = "slot.manage", "Block and unblock slots"
    COURT_MANAGE = "court.manage", "Manage courts"
    VENUE_MANAGE = "venue.manage", "Edit venue details"
    STAFF_MANAGE = "staff.manage", "Manage staff and roles"
    ANALYTICS_VIEW = "analytics.view", "View analytics"
    PAYOUT_VIEW = "payout.view", "View payouts and revenue"
    PAYMENT_RECORD = "payment.record", "Record payments taken"
    PRICING_MANAGE = "pricing.manage", "Set prices and holidays"
    TOURNAMENT_MANAGE = "tournament.manage", "Run tournaments"
    REGULAR_MANAGE = "regular.manage", "Approve and end regular bookings"
    CONDUCT_MANAGE = "conduct.manage", "Flag and ban phone numbers"


class VenueRole(models.TextChoices):
    OWNER = "owner", "Owner"
    MANAGER = "manager", "Manager"
    STAFF = "staff", "Staff"


ROLE_PERMS = {
    VenueRole.OWNER: frozenset(Perm.values),
    VenueRole.MANAGER: frozenset(Perm.values) - {Perm.PAYOUT_VIEW},
    # Staff take money at the counter, but do not set what it costs.
    VenueRole.STAFF: frozenset(
        {
            Perm.BOOKING_VIEW,
            Perm.BOOKING_CREATE,
            Perm.BOOKING_CANCEL,
            Perm.SLOT_MANAGE,
            Perm.PAYMENT_RECORD,
            # Staff record scores on the day; owners and managers set the
            # tournament up.
            Perm.TOURNAMENT_MANAGE,
        }
    ),
}


class PlatformRole(models.TextChoices):
    PLAYER = "player", "Player"
    SUPPORT = "support", "Platform support"
    ADMIN = "admin", "Platform admin"


class UserManager(BaseUserManager):
    def by_phone(self, raw):
        """Look up by any phone format the user might type.

        Phones are stored E.164, so `filter(phone="9841234567")` silently misses.
        Always route user-supplied numbers through here.
        """
        try:
            return self.filter(phone=normalize_phone(raw))
        except ValidationError:
            return self.none()

    def create_user(self, phone, password=None, **extra):
        phone = normalize_phone(phone)
        email = extra.pop("email", "") or ""
        user = self.model(phone=phone, email=self.normalize_email(email).lower(), **extra)
        user.set_password(password)
        user.full_clean(exclude=["password"])
        user.save(using=self._db)
        return user

    def create_superuser(self, phone, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("platform_role", PlatformRole.ADMIN)
        return self.create_user(phone, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    phone = models.CharField(
        max_length=20, unique=True, validators=[validate_phone], db_index=True
    )
    # Optional and only unique when present. Not a login credential.
    email = models.EmailField(blank=True, default="")
    full_name = models.CharField(max_length=120, blank=True, default="")
    platform_role = models.CharField(
        max_length=16, choices=PlatformRole.choices, default=PlatformRole.PLAYER
    )
    phone_verified = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "phone"
    REQUIRED_FIELDS = []

    class Meta:
        constraints = [
            models.UniqueConstraint(
                models.functions.Lower("email"),
                condition=~models.Q(email=""),
                name="unique_email_when_set",
            )
        ]

    def __str__(self):
        return self.full_name or self.phone

    def save(self, *args, **kwargs):
        self.phone = normalize_phone(self.phone)
        self.email = (self.email or "").strip().lower()
        super().save(*args, **kwargs)

    @property
    def is_platform_admin(self):
        return self.platform_role == PlatformRole.ADMIN or self.is_superuser

    def permissions_for(self, venue_id):
        """Permission codes this user holds at one venue. Platform admins hold all."""
        if self.is_platform_admin:
            return frozenset(Perm.values)
        m = self.memberships.filter(venue_id=venue_id, is_active=True).first()
        return m.permissions if m else frozenset()


class Membership(models.Model):
    """A user's role at one venue. This is the per-venue RBAC record."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="memberships")
    venue = models.ForeignKey("venues.Venue", on_delete=models.CASCADE, related_name="members")
    role = models.CharField(max_length=16, choices=VenueRole.choices, default=VenueRole.STAFF)
    # Grants beyond the role's defaults. Revokes are done by changing role.
    extra_permissions = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "venue"], name="one_membership_per_venue")
        ]
        ordering = ("venue__name",)

    def __str__(self):
        return f"{self.user} @ {self.venue} ({self.role})"

    @property
    def permissions(self):
        return ROLE_PERMS[VenueRole(self.role)] | frozenset(self.extra_permissions)
