"""Celery tasks.

Sending happens outside the request so a slow or failing gateway never delays a
booking, and a failure is a retryable row rather than a lost message.
"""

import logging

from celery import shared_task
from django.utils import timezone

from .backends import get_backend
from .models import Notification, Status

logger = logging.getLogger("booksal.notifications")

MAX_ATTEMPTS = 3


@shared_task(name="notifications.send")
def send_notification(notification_id):
    notification = Notification.objects.filter(pk=notification_id).first()
    if not notification:
        return "gone"

    # Re-check status: the booking may have been cancelled between queueing and
    # the worker picking this up.
    if notification.status != Status.PENDING:
        return notification.status
    if not notification.is_due:
        return "not due"

    notification.attempts += 1
    result = get_backend().send(notification.to_phone, notification.body)

    if result.ok:
        notification.status = Status.SENT
        notification.sent_at = timezone.now()
        notification.provider_id = result.provider_id
        notification.error = ""
    else:
        notification.error = result.error
        # Give up after a few tries rather than retrying a bad number forever.
        notification.status = (
            Status.FAILED if notification.attempts >= MAX_ATTEMPTS else Status.PENDING
        )
        logger.warning(
            "SMS to %s failed (attempt %s): %s",
            notification.to_phone,
            notification.attempts,
            result.error,
        )

    notification.save(
        update_fields=["status", "sent_at", "attempts", "error", "provider_id"]
    )
    return notification.status


@shared_task(name="notifications.sweep")
def send_due_notifications(limit=200):
    """Pick up anything scheduled whose time has come.

    Reminders are stored with a `scheduled_for` rather than handed to Celery with
    a long eta: a booking two weeks out would otherwise sit in a broker queue
    where it cannot be inspected, edited or cancelled.
    """
    due = Notification.objects.filter(
        status=Status.PENDING, scheduled_for__lte=timezone.now()
    ).values_list("pk", flat=True)[:limit]

    count = 0
    for pk in list(due):
        send_notification.delay(pk)
        count += 1
    return count
