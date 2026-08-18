from django.conf import settings
from django.db import models


class Event(models.TextChoices):
    """Every reason the platform sends someone a message.

    Names are stable, because templates key off them.
    """

    BOOKING_CONFIRMED = "booking.confirmed", "Booking confirmed"
    BOOKING_REMINDER = "booking.reminder", "Game reminder"
    BOOKING_CANCELLED = "booking.cancelled", "Booking cancelled"
    BOOKING_NEW_FOR_VENUE = "booking.new_for_venue", "New booking, for venue staff"
    PAYMENT_RECEIVED = "payment.received", "Payment received"
    OTP_VERIFY = "otp.verify", "Phone verification code"
    REGULAR_REQUESTED = "regular.requested", "Regular booking requested"
    REGULAR_APPROVED = "regular.approved", "Regular booking approved"
    REGULAR_REJECTED = "regular.rejected", "Regular booking rejected"
    REGULAR_WEEK_SKIPPED = "regular.week_skipped", "A week of a regular is unavailable"
    REGULAR_ENDED = "regular.ended", "Regular booking ended"
    GAME_JOINED = "game.joined", "Someone joined your game"
    GAME_JOIN_REQUEST = "game.join_request", "Someone asked to join your game"
    GAME_JOIN_APPROVED = "game.join_approved", "You are in the game"
    GAME_JOIN_DECLINED = "game.join_declined", "Game request declined"
    GAME_LEFT = "game.left", "A player pulled out"
    GAME_REMOVED = "game.removed", "Removed from a game"
    WAITLIST_JOINED = "waitlist.joined", "Added to a waitlist"
    WAITLIST_SLOT_FREE = "waitlist.slot_free", "A waited-for slot came free"


class Channel(models.TextChoices):
    SMS = "sms", "SMS"


class Template(models.Model):
    """The message body for one event, editable by platform staff.

    Kept in the database rather than in code so an operator can fix a typo or
    reword a message without a deploy, which is the whole point of the
    superadmin panel.
    """

    event = models.CharField(max_length=32, choices=Event.choices)
    channel = models.CharField(max_length=8, choices=Channel.choices, default=Channel.SMS)
    # Placeholders in {braces}. Unknown ones are left alone rather than raising,
    # so a bad edit degrades to an odd message instead of no message.
    body = models.TextField(
        help_text="Use {placeholders}. Available ones are listed beside each event."
    )
    is_active = models.BooleanField(default=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("event",)
        constraints = [
            models.UniqueConstraint(
                fields=["event", "channel"], name="one_template_per_event_channel"
            )
        ]

    def __str__(self):
        return f"{self.get_event_display()} ({self.channel})"

    def render(self, context):
        """Fill placeholders. A missing key leaves the placeholder visible."""
        body = self.body
        for key, value in context.items():
            body = body.replace("{" + key + "}", str(value))
        return body


class Status(models.TextChoices):
    PENDING = "pending", "Waiting to send"
    SENT = "sent", "Sent"
    FAILED = "failed", "Failed"
    CANCELLED = "cancelled", "Cancelled"
    SKIPPED = "skipped", "Skipped"


class Notification(models.Model):
    """One message to one person.

    Rows are created immediately and sent by a worker, so a send that fails is
    visible and retryable rather than lost inside a request.
    """

    event = models.CharField(max_length=32, choices=Event.choices)
    channel = models.CharField(max_length=8, choices=Channel.choices, default=Channel.SMS)
    # Phone is stored separately from the user: a walk-in has no account, and a
    # user might change their number after the message was queued.
    to_phone = models.CharField(max_length=20)
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    body = models.TextField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)

    # Null means send as soon as a worker picks it up.
    scheduled_for = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    error = models.CharField(max_length=300, blank=True)
    provider_id = models.CharField(max_length=80, blank=True)

    booking = models.ForeignKey(
        "bookings.Booking",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    venue = models.ForeignKey(
        "venues.Venue",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["status", "scheduled_for"]),
            models.Index(fields=["booking"]),
        ]

    def __str__(self):
        return f"{self.get_event_display()} to {self.to_phone} ({self.status})"

    @property
    def is_due(self):
        from django.utils import timezone

        return self.scheduled_for is None or self.scheduled_for <= timezone.now()


class PhoneVerification(models.Model):
    """A one-time code proving someone holds a phone number.

    The code is hashed: a leaked database should not let anyone verify numbers
    they do not own.
    """

    phone = models.CharField(max_length=20, db_index=True)
    code_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    MAX_ATTEMPTS = 5

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"Verification for {self.phone}"

    @property
    def is_expired(self):
        from django.utils import timezone

        return timezone.now() >= self.expires_at

    @property
    def is_exhausted(self):
        return self.attempts >= self.MAX_ATTEMPTS
