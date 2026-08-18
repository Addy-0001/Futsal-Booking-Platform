import logging

from celery import shared_task

logger = logging.getLogger("booksal.regulars")


@shared_task(name="regulars.extend")
def extend_regulars():
    """Roll every live regular forward to the horizon. Nightly.

    Without this a regular would quietly run out of booked weeks and the slot
    would go back on sale to everyone else.
    """
    from .services import extend_all

    booked, skipped = extend_all()
    if booked or skipped:
        logger.info("Regulars extended: %s booked, %s skipped", booked, skipped)
    return {"booked": booked, "skipped": skipped}
