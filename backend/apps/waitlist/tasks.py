import logging

from celery import shared_task

logger = logging.getLogger("booksal.waitlist")


@shared_task(name="waitlist.expire")
def expire_waitlist():
    """Close entries whose slot has already started."""
    from .services import expire_past

    closed = expire_past()
    if closed:
        logger.info("Waitlist entries expired: %s", closed)
    return closed
