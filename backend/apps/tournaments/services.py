"""Generating fixtures, holding court time, and working out who is winning.

Court time is claimed by creating a real Booking, so the F02 conflict engine is
the single authority on whether a pitch is free. A tournament cannot double-book
a court any more than a player can.
"""

import math
import random
import string
from datetime import datetime, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.bookings.models import Source
from apps.bookings.services import SlotUnavailable, create_booking, is_free

from .models import (
    Format,
    Group,
    Match,
    MatchStatus,
    TeamStatus,
    Tournament,
    TournamentStatus,
)


# Fixture generation ------------------------------------------------------


def _next_power_of_two(n):
    return 1 if n < 2 else 2 ** math.ceil(math.log2(n))


def _same_group(a, b):
    """Two teams that came out of the same group. Never true outside that format."""
    return a is not None and b is not None and a.group_id and a.group_id == b.group_id


def _avoid_group_clashes(pairs):
    """Swap away sides so no first-round tie is a rerun of a group match.

    The winners-then-runners-up ordering already avoids this when the bracket is
    full, but a bracket padded with byes can still pair two teams from the same
    group. One swap fixes both ties. Mutates `pairs` in place.
    """
    for i, pair in enumerate(pairs):
        if not _same_group(*pair):
            continue
        for j, other in enumerate(pairs):
            if i == j:
                continue
            if not _same_group(pair[0], other[1]) and not _same_group(other[0], pair[1]):
                pairs[i] = (pair[0], other[1])
                pairs[j] = (other[0], pair[1])
                break
    return pairs


def build_knockout(tournament, teams=None, round_offset=0):
    """Lay out a single-elimination bracket, byes to the top seeds.

    Pairs the bracket the standard way (1 v last, 2 v second-last), then gives
    the byes to the highest seeds, which is the convention every player expects.

    `teams` overrides the seeding order, which is how the groups format feeds its
    qualifiers in. `round_offset` pushes the bracket past the group matchdays so
    the round numbers still read straight through the competition.
    """
    if teams is None:
        teams = list(tournament.accepted_teams)
    if len(teams) < 2:
        raise ValidationError({"teams": "A knockout needs at least two accepted teams."})

    size = _next_power_of_two(len(teams))
    # Pad with None: a slot with no team is a bye for its opponent.
    padded = teams + [None] * (size - len(teams))

    first_round = []
    for i in range(size // 2):
        first_round.append((padded[i], padded[size - 1 - i]))
    _avoid_group_clashes(first_round)

    total_rounds = int(math.log2(size))
    matches_by_round = {}

    for round_number in range(1, total_rounds + 1):
        count = size // (2**round_number)
        matches = []
        for order in range(count):
            home = away = None
            if round_number == 1:
                home, away = first_round[order]
            matches.append(
                Match.objects.create(
                    tournament=tournament,
                    round_number=round_offset + round_number,
                    order=order,
                    home=home,
                    away=away,
                )
            )
        matches_by_round[round_number] = matches

    # Wire each match to its parent, so a result can advance a team on its own.
    for round_number in range(1, total_rounds):
        for order, match in enumerate(matches_by_round[round_number]):
            parent = matches_by_round[round_number + 1][order // 2]
            match.feeds_into = parent
            match.feeds_slot = "home" if order % 2 == 0 else "away"
            match.save(update_fields=["feeds_into", "feeds_slot"])

    # A bye is decided the moment the bracket exists. Mark it a walkover so it is
    # not a fixture waiting to be played, then push the team through.
    for match in matches_by_round[1]:
        if match.is_bye:
            match.status = MatchStatus.WALKOVER
            match.save(update_fields=["status"])
            advance_winner(match)

    return sum(len(m) for m in matches_by_round.values())


def _round_robin(teams, cycles):
    """Circle method. Yields (matchday, home, away), matchday counting from 1.

    Everyone plays everyone. With an odd number of teams one sits out each
    matchday, which the circle method handles by rotating a ghost team.
    """
    rotation = list(teams)
    if len(rotation) % 2:
        rotation.append(None)  # the team that sits out this matchday

    half = len(rotation) // 2
    matchdays = len(rotation) - 1
    day = 0

    for cycle in range(cycles):
        for _ in range(matchdays):
            day += 1
            for i in range(half):
                home, away = rotation[i], rotation[-1 - i]
                if home is None or away is None:
                    continue
                # Swap ends on the second cycle so home advantage is shared.
                if cycle % 2:
                    home, away = away, home
                yield day, home, away
            # Rotate, holding the first team fixed.
            rotation = [rotation[0]] + [rotation[-1]] + rotation[1:-1]


def build_league(tournament):
    """One round-robin across every accepted team."""
    teams = list(tournament.accepted_teams)
    if len(teams) < 2:
        raise ValidationError({"teams": "A league needs at least two accepted teams."})

    order_in_round = {}
    created = 0
    for day, home, away in _round_robin(teams, tournament.rounds):
        Match.objects.create(
            tournament=tournament,
            round_number=day,
            order=order_in_round.get(day, 0),
            home=home,
            away=away,
        )
        order_in_round[day] = order_in_round.get(day, 0) + 1
        created += 1
    return created


GROUP_NAMES = string.ascii_uppercase


def draw_groups(tournament):
    """Shuffle the accepted teams and deal them into groups.

    An open draw by choice: seeding pots would keep the strong teams apart, but a
    local competition is better served by a draw everyone can watch and believe.
    Staff can still move a team afterwards and regenerate.
    """
    teams = list(tournament.accepted_teams)
    needed = tournament.group_count * 2
    if len(teams) < needed:
        raise ValidationError(
            {
                "teams": f"{tournament.group_count} groups need at least {needed} accepted "
                f"teams; there are {len(teams)}."
            }
        )

    tournament.groups.all().delete()
    groups = [
        Group.objects.create(tournament=tournament, name=GROUP_NAMES[i], order=i)
        for i in range(tournament.group_count)
    ]

    random.shuffle(teams)
    for i, team in enumerate(teams):
        team.group = groups[i % len(groups)]
        team.save(update_fields=["group"])
    return groups


def build_group_stage(tournament):
    """A round-robin inside every group.

    Groups play in parallel: group A's first matchday and group B's are both
    matchday 1, so the competition reads the way a World Cup does.
    """
    order_in_round = {}
    created = 0
    for group in draw_groups(tournament):
        teams = list(group.teams.order_by("seed", "created_at"))
        for day, home, away in _round_robin(teams, tournament.rounds):
            Match.objects.create(
                tournament=tournament,
                group=group,
                round_number=day,
                order=order_in_round.get(day, 0),
                home=home,
                away=away,
            )
            order_in_round[day] = order_in_round.get(day, 0) + 1
            created += 1
    return created


@transaction.atomic
def generate_fixtures(tournament):
    """Wipe any existing fixtures and build them fresh.

    Regenerating releases every court a previous attempt was holding, so a
    reshuffle never leaves orphaned bookings blocking the pitch.
    """
    if tournament.status in (TournamentStatus.FINISHED, TournamentStatus.CANCELLED):
        raise ValidationError({"status": "This tournament is over."})

    for match in tournament.matches.select_related("booking"):
        release_court(match)
    tournament.matches.all().delete()

    if tournament.format == Format.KNOCKOUT:
        count = build_knockout(tournament)
    elif tournament.format == Format.GROUPS:
        # The group stage only. The bracket is drawn later, once the groups are
        # decided, because there is nothing to seed it with until then.
        count = build_group_stage(tournament)
    else:
        count = build_league(tournament)

    if tournament.status in (TournamentStatus.DRAFT, TournamentStatus.OPEN):
        tournament.status = TournamentStatus.CLOSED
        tournament.save(update_fields=["status"])

    return count


# Court time ---------------------------------------------------------------


def release_court(match):
    """Give the pitch back. Cancels the booking rather than deleting it, so the
    venue's history still shows the slot was held."""
    if match.booking_id:
        booking = match.booking
        match.booking = None
        match.save(update_fields=["booking"])
        booking.cancel()


def hold_court(match, court, starts_at):
    """Claim a court for this match, through the normal booking path.

    Raises exactly like a player's booking would if the slot is taken, which is
    the point: tournaments get no special privilege over the conflict engine.
    """
    tournament = match.tournament
    ends_at = starts_at + timedelta(minutes=tournament.match_minutes)

    release_court(match)

    booking = create_booking(
        court,
        starts_at,
        ends_at,
        created_by=None,
        allow_past=True,
        guest_name=f"{tournament.name}: {match.home or 'TBC'} v {match.away or 'TBC'}"[:120],
        # Counter source: the venue is running this itself, so no commission.
        source=Source.COUNTER,
        notes=f"Tournament fixture, round {match.round_number}",
    )

    match.booking = booking
    match.court = court
    match.starts_at = starts_at
    match.save(update_fields=["booking", "court", "starts_at"])
    return booking


def _free_slots(venue, courts, day, minutes, needed):
    """Candidate start times on one day, in order, across the given courts."""
    tz = timezone.get_current_timezone()
    hours = venue.hours.filter(weekday=day.weekday()).first()
    if not hours:
        return []

    slots = []
    cursor = timezone.make_aware(datetime.combine(day, hours.opens_at), tz)
    closes = timezone.make_aware(datetime.combine(day, hours.closes_at), tz)
    step = timedelta(minutes=minutes)

    while cursor + step <= closes and len(slots) < needed:
        for court in courts:
            if is_free(court, cursor, cursor + step):
                slots.append((court, cursor))
                break
        cursor += step
    return slots


def auto_schedule(tournament, courts, start_day=None):
    """Lay unscheduled fixtures onto the first free slots, in fixture order.

    A proposal, not a commitment: staff can move any match afterwards. Matches
    that will not fit are left unscheduled rather than crammed in, so the gap is
    visible instead of silent.
    """
    if not courts:
        raise ValidationError({"courts": "Pick at least one court."})

    # Matches with both teams still TBC are included on purpose: a knockout
    # reserves the final's court before anyone knows who is in it.
    pending = list(
        tournament.matches.filter(
            booking__isnull=True, status=MatchStatus.SCHEDULED
        ).order_by("round_number", "order")
    )
    # A bye needs no pitch.
    pending = [m for m in pending if not m.is_bye]
    if not pending:
        return 0

    day = start_day or tournament.starts_on
    last_day = tournament.ends_on or (day + timedelta(days=14))
    placed = 0

    while pending and day <= last_day:
        slots = _free_slots(
            tournament.venue, courts, day, tournament.match_minutes, len(pending)
        )
        for court, starts_at in slots:
            if not pending:
                break
            match = pending[0]
            try:
                hold_court(match, court, starts_at)
                pending.pop(0)
                placed += 1
            except (SlotUnavailable, ValidationError):
                # Something took the slot between the check and the write.
                continue
        day += timedelta(days=1)

    return placed


# Results ------------------------------------------------------------------


def advance_winner(match):
    """Move the winner into its parent match.

    Called after every knockout result, and once at generation for byes.
    """
    if not match.feeds_into_id:
        return None
    winner = match.winner
    if not winner:
        return None

    parent = match.feeds_into
    setattr(parent, match.feeds_slot, winner)
    parent.save(update_fields=[match.feeds_slot])

    # A bye in the next round resolves immediately too.
    if parent.is_bye and parent.round_number < _final_round(match.tournament):
        advance_winner(parent)
    return parent


def _final_round(tournament):
    last = tournament.matches.order_by("-round_number").first()
    return last.round_number if last else 1


@transaction.atomic
def record_result(match, home_score, away_score, status=MatchStatus.PLAYED):
    """Save a score and, in a knockout, push the winner through."""
    if match.is_knockout and home_score == away_score:
        raise ValidationError(
            {"away_score": "A knockout match cannot be drawn. Record the shootout result."}
        )

    match.home_score = home_score
    match.away_score = away_score
    match.status = status
    match.save(update_fields=["home_score", "away_score", "status"])

    if match.is_knockout:
        advance_winner(match)

    tournament = match.tournament
    unplayed = tournament.matches.filter(status=MatchStatus.SCHEDULED).exists()
    # A groups tournament with its group stage done is not finished: its bracket
    # has not been drawn yet.
    awaiting_bracket = (
        tournament.format == Format.GROUPS
        and not tournament.matches.filter(group__isnull=True).exists()
    )

    if not unplayed and not awaiting_bracket:
        tournament.status = TournamentStatus.FINISHED
        tournament.save(update_fields=["status"])
    elif tournament.status == TournamentStatus.CLOSED:
        tournament.status = TournamentStatus.RUNNING
        tournament.save(update_fields=["status"])

    return match


WIN_POINTS, DRAW_POINTS = 3, 1


def standings(tournament, group=None):
    """League table. Points, then goal difference, then goals scored, then name.

    Computed rather than stored: a corrected score should change the table
    immediately, with no reconciliation step.

    Pass a `group` for one group's table. Knockout results are then excluded, so
    a team's bracket run cannot leak back into the group it came out of.
    """
    teams = group.teams.order_by("seed", "created_at") if group else tournament.accepted_teams
    table = {
        team.id: {
            "team": team.id,
            "name": team.name,
            "played": 0,
            "won": 0,
            "drawn": 0,
            "lost": 0,
            "goals_for": 0,
            "goals_against": 0,
            "goal_difference": 0,
            "points": 0,
        }
        for team in teams
    }

    played = tournament.matches.filter(
        status__in=(MatchStatus.PLAYED, MatchStatus.WALKOVER),
        home_score__isnull=False,
        away_score__isnull=False,
    ).select_related("home", "away")
    if group:
        played = played.filter(group=group)

    for match in played:
        for team, scored, conceded in (
            (match.home_id, match.home_score, match.away_score),
            (match.away_id, match.away_score, match.home_score),
        ):
            row = table.get(team)
            if row is None:
                continue
            row["played"] += 1
            row["goals_for"] += scored
            row["goals_against"] += conceded
            if scored > conceded:
                row["won"] += 1
                row["points"] += WIN_POINTS
            elif scored == conceded:
                row["drawn"] += 1
                row["points"] += DRAW_POINTS
            else:
                row["lost"] += 1

    for row in table.values():
        row["goal_difference"] = row["goals_for"] - row["goals_against"]

    return sorted(
        table.values(),
        key=lambda r: (-r["points"], -r["goal_difference"], -r["goals_for"], r["name"]),
    )


def group_tables(tournament):
    """Every group's table, in group order."""
    return [
        {
            "group": group.id,
            "name": group.name,
            "qualify": tournament.qualifiers_per_group,
            "rows": standings(tournament, group=group),
        }
        for group in tournament.groups.all()
    ]


def qualifiers(tournament):
    """Who comes out of the groups, ordered ready for the bracket.

    Winners first in group order, then runners-up, and so on. Fed into the
    standard 1-v-last pairing, that puts group A's winner against the last
    group's runner-up rather than against its own group.
    """
    from .models import Team

    n = tournament.qualifiers_per_group
    by_rank = []
    for group in tournament.groups.all():
        table = standings(tournament, group=group)
        if len(table) < n:
            raise ValidationError(
                {
                    "qualifiers_per_group": f"Group {group.name} has only {len(table)} "
                    f"teams, so {n} cannot qualify from it."
                }
            )
        by_rank.append([row["team"] for row in table[:n]])

    ordered = [ids[rank] for rank in range(n) for ids in by_rank]
    teams = Team.objects.select_related("group").in_bulk(ordered)
    return [teams[team_id] for team_id in ordered]


@transaction.atomic
def generate_knockout(tournament):
    """Draw the bracket from the group tables. Staff trigger this deliberately.

    Not automatic on the last group result: a mistyped score should be correctable
    before the bracket locks in and starts holding courts.
    """
    if tournament.format != Format.GROUPS:
        raise ValidationError({"format": "Only a groups tournament has a bracket to draw."})
    if not tournament.groups.exists():
        raise ValidationError({"detail": "Generate the group stage first."})

    remaining = tournament.matches.filter(
        group__isnull=False, status=MatchStatus.SCHEDULED
    ).count()
    if remaining:
        raise ValidationError(
            {"detail": f"{remaining} group matches still to play."}
        )

    # Redrawing releases the courts the previous bracket was holding.
    previous = tournament.matches.filter(group__isnull=True).select_related("booking")
    for match in previous:
        release_court(match)
    tournament.matches.filter(group__isnull=True).delete()

    last_group_round = (
        tournament.matches.filter(group__isnull=False)
        .order_by("-round_number")
        .values_list("round_number", flat=True)
        .first()
        or 0
    )
    count = build_knockout(
        tournament, teams=qualifiers(tournament), round_offset=last_group_round
    )

    if tournament.status == TournamentStatus.FINISHED:
        tournament.status = TournamentStatus.RUNNING
        tournament.save(update_fields=["status"])
    return count


def champion(tournament):
    """Who won. The final's winner, or the top of the table."""
    if tournament.format in (Format.KNOCKOUT, Format.GROUPS):
        final = (
            tournament.matches.filter(group__isnull=True)
            .order_by("-round_number", "order")
            .first()
        )
        return final.winner if final else None

    table = standings(tournament)
    if not table or tournament.status != TournamentStatus.FINISHED:
        return None
    from .models import Team

    return Team.objects.filter(pk=table[0]["team"]).first()
