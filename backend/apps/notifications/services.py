"""Deciding what to send, to whom, and when.

Callers say `notify(Event.BOOKING_CONFIRMED, booking=b)` and nothing else. All
the template lookup, phone resolution and scheduling lives here, so a feature
that wants to send something never learns how sending works.
"""

import logging
import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.utils import timezone

from .models import Channel, Event, Notification, PhoneVerification, Status, Template

logger = logging.getLogger("booksal.notifications")

# What each event's template may use. Shown next to the editor so an operator
# knows what is available without reading code.
PLACEHOLDERS = {
    Event.BOOKING_CONFIRMED: ["name", "venue", "court", "date", "time", "price"],
    Event.BOOKING_REMINDER: ["name", "venue", "court", "date", "time"],
    Event.BOOKING_CANCELLED: ["name", "venue", "court", "date", "time"],
    Event.BOOKING_NEW_FOR_VENUE: ["venue", "court", "date", "time", "who", "price"],
    Event.PAYMENT_RECEIVED: ["name", "venue", "amount", "balance"],
    Event.OTP_VERIFY: ["code", "minutes"],
    Event.REGULAR_REQUESTED: ["name", "venue", "court", "weekday", "time"],
    Event.REGULAR_APPROVED: ["name", "venue", "court", "weekday", "time"],
    Event.REGULAR_REJECTED: ["name", "venue", "court", "weekday", "time", "reason"],
    Event.REGULAR_WEEK_SKIPPED: ["name", "venue", "court", "weekday", "time", "date", "reason"],
    Event.REGULAR_ENDED: ["name", "venue", "court", "weekday", "time", "reason"],
    Event.GAME_JOINED: ["player", "game", "where", "date", "time", "spots"],
    Event.GAME_JOIN_REQUEST: ["player", "game", "where", "date", "time"],
    Event.GAME_JOIN_APPROVED: ["game", "where", "date", "time", "host"],
    Event.GAME_JOIN_DECLINED: ["game", "where", "date", "time"],
    Event.GAME_LEFT: ["player", "game", "where", "date", "time", "spots"],
    Event.GAME_REMOVED: ["game", "where", "date", "time"],
    Event.WAITLIST_JOINED: ["name", "venue", "court", "date", "time"],
    Event.WAITLIST_SLOT_FREE: ["name", "venue", "court", "date", "time"],
}

DEFAULT_TEMPLATES = {
    Event.BOOKING_CONFIRMED: (
        "Booked: {venue}, {court} on {date} at {time}. {price}. See you there."
    ),
    Event.BOOKING_REMINDER: "Reminder: {venue}, {court} today at {time}.",
    Event.BOOKING_CANCELLED: "Cancelled: {venue}, {court} on {date} at {time}.",
    Event.BOOKING_NEW_FOR_VENUE: (
        "New booking at {venue}: {court}, {date} {time}, {who}. {price}."
    ),
    Event.PAYMENT_RECEIVED: "Received {amount} at {venue}. Balance {balance}.",
    Event.OTP_VERIFY: "{code} is your Booksal code. It expires in {minutes} minutes.",
    Event.REGULAR_REQUESTED: (
        "Your regular {weekday} {time} slot at {venue} has been requested. "
        "The venue will confirm."
    ),
    Event.REGULAR_APPROVED: "Approved: your regular {weekday} {time} slot at {venue}.",
    Event.REGULAR_REJECTED: (
        "Your regular {weekday} {time} request at {venue} was declined. {reason}"
    ),
    Event.REGULAR_WEEK_SKIPPED: (
        "Your regular {weekday} {time} at {venue} is not available on {date}. {reason}"
    ),
    Event.REGULAR_ENDED: (
        "Your regular {weekday} {time} at {venue} has ended. {reason}"
    ),
    Event.GAME_JOINED: (
        "{player} joined your game at {where} on {date} {time}. {spots} spots left."
    ),
    Event.GAME_JOIN_REQUEST: (
        "{player} wants to join your game at {where} on {date} {time}. Approve or decline."
    ),
    Event.GAME_JOIN_APPROVED: (
        "You are in: {game} at {where}, {date} {time}. Host is {host}."
    ),
    Event.GAME_JOIN_DECLINED: "Your request to join {game} at {where} was declined.",
    Event.GAME_LEFT: (
        "{player} pulled out of your game at {where} on {date} {time}. {spots} spots left."
    ),
    Event.GAME_REMOVED: "You were removed from {game} at {where} on {date} {time}.",
    Event.WAITLIST_JOINED: (
        "You are on the list for {venue}, {court} on {date} at {time}. "
        "We will text you if it frees up."
    ),
    Event.WAITLIST_SLOT_FREE: (
        "{court} at {venue} is free on {date} at {time}. First to book gets it."
    ),
}


def ensure_templates():
    """Create any missing template. Never overwrites an operator's wording."""
    created = 0
    for event, body in DEFAULT_TEMPLATES.items():
        _, made = Template.objects.get_or_create(
            event=event, channel=Channel.SMS, defaults={"body": body}
        )
        created += int(made)
    return created


def queue(event, *, phone, context, recipient=None, booking=None, venue=None,
          scheduled_for=None):
    """Create one pending notification. Returns None when it should not be sent.

    Silently skipping is deliberate: a missing phone or a disabled template is a
    configuration matter, not something that should break a booking.
    """
    if not phone:
        return None

    template = Template.objects.filter(
        event=event, channel=Channel.SMS, is_active=True
    ).first()
    if not template:
        logger.info("No active template for %s, skipping", event)
        return None

    notification = Notification.objects.create(
        event=event,
        channel=Channel.SMS,
        to_phone=phone,
        recipient=recipient,
        body=template.render(context),
        booking=booking,
        venue=venue,
        scheduled_for=scheduled_for,
    )

    # Anything due now goes straight to a worker; the rest waits for the sweeper.
    if scheduled_for is None:
        from .tasks import send_notification

        send_notification.delay(notification.pk)

    return notification


def _booking_context(booking):
    local_start = timezone.localtime(booking.start_at)
    return {
        "name": (booking.user.full_name or "there") if booking.user_id else (
            booking.guest_name or "there"
        ),
        "who": booking.who,
        "venue": booking.court.venue.name,
        "court": booking.court.name,
        "date": f"{local_start:%d %b}",
        "time": f"{local_start:%H:%M}",
        "price": f"Rs. {booking.price:,.0f}" if booking.price else "Price at the venue",
    }


def booking_phone(booking):
    """Who to text about this booking. A walk-in may have left a number."""
    if booking.user_id:
        return booking.user.phone
    return booking.guest_phone or ""


def notify_booking_confirmed(booking, *, confirm=True):
    """Confirmation now, plus a reminder scheduled before the game.

    `confirm=False` keeps the reminder but drops the confirmation and the staff
    alert. A regular booking rolls out weeks at a time and announces itself once,
    but each of those games still deserves its reminder.
    """
    venue = booking.court.venue
    if not venue.notifications_enabled:
        return

    context = _booking_context(booking)
    if confirm:
        queue(
            Event.BOOKING_CONFIRMED,
            phone=booking_phone(booking),
            context=context,
            recipient=booking.user,
            booking=booking,
            venue=venue,
        )

    remind_at = booking.start_at - timedelta(hours=venue.reminder_hours)
    # A booking made an hour before kickoff should not get a reminder for a time
    # that has already passed.
    if venue.reminder_hours and remind_at > timezone.now():
        queue(
            Event.BOOKING_REMINDER,
            phone=booking_phone(booking),
            context=context,
            recipient=booking.user,
            booking=booking,
            venue=venue,
            scheduled_for=remind_at,
        )

    if confirm and venue.notify_staff_on_booking:
        from apps.accounts.models import Membership

        for membership in Membership.objects.filter(
            venue=venue, is_active=True, user__is_active=True
        ).select_related("user"):
            queue(
                Event.BOOKING_NEW_FOR_VENUE,
                phone=membership.user.phone,
                context=context,
                recipient=membership.user,
                booking=booking,
                venue=venue,
            )


def cancel_reminder(booking):
    """A reminder for a cancelled game is worse than no reminder at all."""
    Notification.objects.filter(
        booking=booking, event=Event.BOOKING_REMINDER, status=Status.PENDING
    ).update(status=Status.CANCELLED)


def notify_booking_cancelled(booking):
    venue = booking.court.venue
    if not venue.notifications_enabled:
        return

    cancel_reminder(booking)

    queue(
        Event.BOOKING_CANCELLED,
        phone=booking_phone(booking),
        context=_booking_context(booking),
        recipient=booking.user,
        booking=booking,
        venue=venue,
    )


def notify_payment_received(payment):
    booking = payment.booking
    venue = booking.court.venue
    if not venue.notifications_enabled or payment.amount <= 0:
        return

    queue(
        Event.PAYMENT_RECEIVED,
        phone=booking_phone(booking),
        context={
            "name": booking.who,
            "venue": venue.name,
            "amount": f"Rs. {payment.amount:,.0f}",
            "balance": f"Rs. {booking.balance:,.0f}",
        },
        recipient=booking.user,
        booking=booking,
        venue=venue,
    )


# Phone verification -------------------------------------------------------

OTP_MINUTES = 10
OTP_RESEND_SECONDS = 60


def _regular_context(regular):
    return {
        "name": regular.who,
        "venue": regular.venue.name,
        "court": regular.court.name,
        "weekday": regular.get_weekday_display(),
        "time": f"{regular.start_time:%H:%M}",
    }


def notify_regular(regular, event, **extra):
    """Message the player about their standing slot.

    One helper for all five regular events: they all go to the same person and
    share the same context, and only the wording differs.
    """
    venue = regular.venue
    if not venue.notifications_enabled:
        return None
    return queue(
        event,
        phone=regular.phone,
        context={**_regular_context(regular), **extra},
        recipient=regular.user,
        venue=venue,
    )


def request_otp(phone):
    """Send a code. Returns (verification, error).

    Rate limited per number, not per account, because the number is what is
    being proved and an attacker would otherwise just make new accounts.
    """
    recent = PhoneVerification.objects.filter(
        phone=phone, created_at__gte=timezone.now() - timedelta(seconds=OTP_RESEND_SECONDS)
    ).first()
    if recent:
        return None, "A code was just sent. Wait a minute before asking for another."

    code = f"{secrets.randbelow(1_000_000):06d}"
    verification = PhoneVerification.objects.create(
        phone=phone,
        code_hash=make_password(code),
        expires_at=timezone.now() + timedelta(minutes=OTP_MINUTES),
    )

    queue(
        Event.OTP_VERIFY,
        phone=phone,
        context={"code": code, "minutes": OTP_MINUTES},
    )
    return verification, ""


def verify_otp(phone, code):
    """Check a code. Returns (ok, error)."""
    verification = (
        PhoneVerification.objects.filter(phone=phone, verified_at__isnull=True)
        .order_by("-created_at")
        .first()
    )
    if not verification:
        return False, "Ask for a code first."
    if verification.is_expired:
        return False, "That code has expired. Ask for a new one."
    if verification.is_exhausted:
        return False, "Too many wrong attempts. Ask for a new code."

    verification.attempts += 1
    verification.save(update_fields=["attempts"])

    if not check_password(code, verification.code_hash):
        return False, "That code is not right."

    verification.verified_at = timezone.now()
    verification.save(update_fields=["verified_at"])

    from apps.accounts.models import User

    User.objects.filter(phone=phone).update(phone_verified=True)
    return True, ""
