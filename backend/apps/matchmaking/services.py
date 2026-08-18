"""Joining games, and keeping listings honest about their own state."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.notifications.models import Event
from apps.notifications.services import queue

from .models import GameJoin, GameListing, JoinPolicy, JoinStatus, ListingStatus


def _context(listing, player=None):
    local = timezone.localtime(listing.starts_at)
    return {
        "game": listing.title,
        "where": listing.where,
        "date": f"{local:%d %b}",
        "time": f"{local:%H:%M}",
        "player": (player.full_name or player.phone) if player else "",
        "host": listing.host.full_name or listing.host.phone,
        "spots": listing.spots_left,
    }


@transaction.atomic
def join(listing, player, message=""):
    """Put a player in a game, or in the queue if the host vets entries.

    Returns the join row. Raises if the game cannot be joined.
    """
    listing.refresh_status()

    if listing.host_id == player.id:
        raise ValidationError({"detail": "You are hosting this game."})
    if not listing.is_joinable:
        raise ValidationError({"detail": "This game is not taking players."})

    existing = GameJoin.objects.filter(listing=listing, player=player).first()
    if existing and existing.status in (JoinStatus.JOINED, JoinStatus.PENDING):
        raise ValidationError({"detail": "You are already on this game."})

    # An instant listing fills on a first come, first served basis, so the count
    # is re-read here rather than trusted from the page the player was looking at.
    wants_approval = listing.join_policy == JoinPolicy.APPROVAL
    status = JoinStatus.PENDING if wants_approval else JoinStatus.JOINED

    if not wants_approval and listing.spots_left <= 0:
        raise ValidationError({"detail": "That game just filled up."})

    if existing:
        existing.status = status
        existing.message = message
        existing.save(update_fields=["status", "message"])
        entry = existing
    else:
        entry = GameJoin.objects.create(
            listing=listing, player=player, status=status, message=message
        )

    listing.refresh_status()

    queue(
        Event.GAME_JOIN_REQUEST if wants_approval else Event.GAME_JOINED,
        phone=listing.host.phone,
        context=_context(listing, player),
        recipient=listing.host,
    )
    return entry


def decide(entry, accept):
    """Host accepts or declines someone waiting."""
    listing = entry.listing
    if accept and listing.spots_left <= 0:
        raise ValidationError({"detail": "The game is already full."})

    entry.status = JoinStatus.JOINED if accept else JoinStatus.DECLINED
    entry.save(update_fields=["status"])
    listing.refresh_status()

    queue(
        Event.GAME_JOIN_APPROVED if accept else Event.GAME_JOIN_DECLINED,
        phone=entry.player.phone,
        context=_context(listing, entry.player),
        recipient=entry.player,
    )
    return entry


def leave(entry, removed_by_host=False):
    """A player pulls out, or the host removes them. Frees the spot either way."""
    entry.status = JoinStatus.REMOVED if removed_by_host else JoinStatus.WITHDRAWN
    entry.save(update_fields=["status"])
    entry.listing.refresh_status()

    # Tell whichever side did not do it.
    if removed_by_host:
        queue(
            Event.GAME_REMOVED,
            phone=entry.player.phone,
            context=_context(entry.listing, entry.player),
            recipient=entry.player,
        )
    else:
        queue(
            Event.GAME_LEFT,
            phone=entry.listing.host.phone,
            context=_context(entry.listing, entry.player),
            recipient=entry.listing.host,
        )
    return entry


def expire_started_listings():
    """Close listings whose kick-off has passed.

    Swept rather than computed on read, so a stale row cannot be joined by a
    request that arrives a second after kick-off.
    """
    stale = GameListing.objects.filter(
        status__in=(ListingStatus.OPEN, ListingStatus.FULL), starts_at__lte=timezone.now()
    )
    return stale.update(status=ListingStatus.EXPIRED)
