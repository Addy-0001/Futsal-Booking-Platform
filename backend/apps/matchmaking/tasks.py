from celery import shared_task

from .services import expire_started_listings


@shared_task(name="matchmaking.expire")
def expire_listings():
    """Runs on the beat schedule. A game that has kicked off is not joinable."""
    return expire_started_listings()
