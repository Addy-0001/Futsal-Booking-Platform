from datetime import datetime, time, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.models import Status as BookingStatus
from apps.bookings.services import create_booking, is_free
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .models import (
    Format,
    Match,
    MatchStatus,
    Team,
    TeamStatus,
    Tournament,
    TournamentStatus,
)
from .services import (
    auto_schedule,
    champion,
    generate_fixtures,
    hold_court,
    record_result,
    release_court,
    standings,
)

PW = "correct-horse-9"


def at(d, hour):
    return timezone.make_aware(
        datetime.combine(d, time(hour)), timezone.get_current_timezone()
    )


class TournamentBase(TestCase):
    def setUp(self):
        self.sport = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(name="Bhaktapur Futsal", notifications_enabled=False)
        for wd in range(7):
            OpeningHours.objects.create(
                venue=self.venue, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        self.court = Court.objects.create(venue=self.venue, sport=self.sport, name="Full Pitch")
        self.half = Court.objects.create(
            venue=self.venue, sport=self.sport, name="Half A", parent=self.court
        )
        self.player = User.objects.create_user(phone="9802400001", password=PW)

        self.day = (timezone.localtime(timezone.now()) + timedelta(days=3)).date()

    def make(self, fmt=Format.KNOCKOUT, teams=4, **kw):
        tournament = Tournament.objects.create(
            venue=self.venue,
            sport=self.sport,
            name=kw.pop("name", "Dashain Cup"),
            format=fmt,
            starts_on=self.day,
            ends_on=self.day + timedelta(days=6),
            entry_fee=Decimal("2000"),
            max_teams=max(teams, 2),
            **kw,
        )
        for i in range(teams):
            Team.objects.create(
                tournament=tournament,
                name=f"Team {chr(65 + i)}",
                captain_name=f"Captain {i}",
                captain_phone=f"98024000{i:02d}",
                status=TeamStatus.ACCEPTED,
                seed=i,
            )
        return tournament


class KnockoutTests(TournamentBase):
    def test_four_teams_make_three_matches(self):
        t = self.make(teams=4)
        self.assertEqual(generate_fixtures(t), 3)
        self.assertEqual(t.matches.filter(round_number=1).count(), 2)
        self.assertEqual(t.matches.filter(round_number=2).count(), 1)

    def test_top_seed_plays_bottom_seed(self):
        t = self.make(teams=4)
        generate_fixtures(t)
        first = t.matches.get(round_number=1, order=0)
        self.assertEqual(first.home.name, "Team A")
        self.assertEqual(first.away.name, "Team D")

    def test_five_teams_get_byes_to_the_top_seeds(self):
        t = self.make(teams=5)
        generate_fixtures(t)

        # An 8-slot bracket: 3 byes, and they go to the highest seeds.
        byes = [m for m in t.matches.filter(round_number=1) if m.is_bye]
        self.assertEqual(len(byes), 3)
        bye_teams = sorted((m.home or m.away).name for m in byes)
        self.assertEqual(bye_teams, ["Team A", "Team B", "Team C"])

    def test_a_bye_advances_without_being_played(self):
        t = self.make(teams=5)
        generate_fixtures(t)
        second_round = t.matches.filter(round_number=2)
        placed = [m for m in second_round if m.home_id or m.away_id]
        self.assertTrue(placed, "byes should have populated round two")

    def test_a_result_advances_the_winner(self):
        t = self.make(teams=4)
        generate_fixtures(t)
        first = t.matches.get(round_number=1, order=0)
        record_result(first, 5, 2)

        final = t.matches.get(round_number=2, order=0)
        self.assertEqual(final.home, first.home)

    def test_a_knockout_cannot_be_drawn(self):
        t = self.make(teams=4)
        generate_fixtures(t)
        first = t.matches.get(round_number=1, order=0)
        with self.assertRaises(ValidationError):
            record_result(first, 2, 2)

    def test_playing_every_match_finishes_the_tournament(self):
        t = self.make(teams=4)
        generate_fixtures(t)
        for match in t.matches.filter(round_number=1):
            record_result(match, 3, 1)
        final = t.matches.get(round_number=2)
        record_result(final, 2, 1)

        t.refresh_from_db()
        self.assertEqual(t.status, TournamentStatus.FINISHED)
        self.assertEqual(champion(t), final.home)

    def test_eight_teams_make_seven_matches_over_three_rounds(self):
        t = self.make(teams=8)
        self.assertEqual(generate_fixtures(t), 7)
        self.assertEqual(t.matches.order_by("-round_number").first().round_number, 3)

    def test_fewer_than_two_teams_is_refused(self):
        t = self.make(teams=1)
        with self.assertRaises(ValidationError):
            generate_fixtures(t)

    def test_only_accepted_teams_are_drawn(self):
        t = self.make(teams=4)
        t.teams.filter(name="Team D").update(status=TeamStatus.PENDING)
        generate_fixtures(t)
        drawn = {
            team.name
            for m in t.matches.all()
            for team in (m.home, m.away)
            if team is not None
        }
        self.assertNotIn("Team D", drawn)


class LeagueTests(TournamentBase):
    def test_four_teams_play_six_matches(self):
        t = self.make(Format.LEAGUE, teams=4)
        self.assertEqual(generate_fixtures(t), 6)

    def test_everyone_plays_everyone_once(self):
        t = self.make(Format.LEAGUE, teams=4)
        generate_fixtures(t)
        pairs = {
            frozenset((m.home_id, m.away_id)) for m in t.matches.all()
        }
        self.assertEqual(len(pairs), 6)

    def test_odd_team_count_gives_everyone_a_rest(self):
        t = self.make(Format.LEAGUE, teams=5)
        # 5 teams, each plays 4 others: 10 matches.
        self.assertEqual(generate_fixtures(t), 10)

    def test_two_rounds_doubles_the_fixtures(self):
        t = self.make(Format.LEAGUE, teams=4, rounds=2)
        self.assertEqual(generate_fixtures(t), 12)

    def test_standings_rank_by_points_then_goal_difference(self):
        t = self.make(Format.LEAGUE, teams=4)
        generate_fixtures(t)
        a, b = t.teams.get(name="Team A"), t.teams.get(name="Team B")

        match = t.matches.filter(home=a, away=b).first() or t.matches.filter(
            home=b, away=a
        ).first()
        # Give A a big win however the fixture fell.
        if match.home_id == a.id:
            record_result(match, 5, 0)
        else:
            record_result(match, 0, 5)

        table = standings(t)
        self.assertEqual(table[0]["name"], "Team A")
        self.assertEqual(table[0]["points"], 3)
        self.assertEqual(table[0]["goal_difference"], 5)

    def test_a_draw_gives_both_a_point(self):
        t = self.make(Format.LEAGUE, teams=4)
        generate_fixtures(t)
        record_result(t.matches.first(), 2, 2)

        table = {r["name"]: r for r in standings(t)}
        scorers = [r for r in table.values() if r["played"] == 1]
        self.assertEqual({r["points"] for r in scorers}, {1})
        self.assertEqual({r["drawn"] for r in scorers}, {1})

    def test_correcting_a_score_changes_the_table_immediately(self):
        t = self.make(Format.LEAGUE, teams=4)
        generate_fixtures(t)
        match = t.matches.first()
        record_result(match, 3, 0)
        self.assertEqual(standings(t)[0]["name"], match.home.name)

        record_result(match, 0, 3)
        self.assertEqual(standings(t)[0]["name"], match.away.name)


class CourtHoldingTests(TournamentBase):
    def test_a_scheduled_match_blocks_the_court(self):
        t = self.make(teams=4)
        generate_fixtures(t)
        match = t.matches.filter(round_number=1).first()

        hold_court(match, self.court, at(self.day, 14))
        self.assertFalse(is_free(self.court, at(self.day, 14), at(self.day, 15)))

    def test_holding_the_full_pitch_blocks_its_halves(self):
        """The court tree applies to tournaments exactly as it does to players."""
        t = self.make(teams=4)
        generate_fixtures(t)
        match = t.matches.filter(round_number=1).first()

        hold_court(match, self.court, at(self.day, 14))
        self.assertFalse(is_free(self.half, at(self.day, 14), at(self.day, 15)))

    def test_a_match_cannot_take_a_slot_a_player_already_booked(self):
        create_booking(self.court, at(self.day, 14), at(self.day, 15), user=self.player)

        t = self.make(teams=4)
        generate_fixtures(t)
        match = t.matches.filter(round_number=1).first()

        with self.assertRaises(ValidationError):
            hold_court(match, self.court, at(self.day, 14))

    def test_releasing_frees_the_court(self):
        t = self.make(teams=4)
        generate_fixtures(t)
        match = t.matches.filter(round_number=1).first()

        hold_court(match, self.court, at(self.day, 14))
        release_court(match)

        match.refresh_from_db()
        self.assertIsNone(match.booking_id)
        self.assertTrue(is_free(self.court, at(self.day, 14), at(self.day, 15)))

    def test_rescheduling_releases_the_old_slot(self):
        t = self.make(teams=4)
        generate_fixtures(t)
        match = t.matches.filter(round_number=1).first()

        hold_court(match, self.court, at(self.day, 14))
        hold_court(match, self.court, at(self.day, 16))

        self.assertTrue(is_free(self.court, at(self.day, 14), at(self.day, 15)))
        self.assertFalse(is_free(self.court, at(self.day, 16), at(self.day, 17)))

    def test_regenerating_releases_every_held_court(self):
        t = self.make(teams=4)
        generate_fixtures(t)
        for i, match in enumerate(t.matches.filter(round_number=1)):
            hold_court(match, self.court, at(self.day, 14 + i))

        generate_fixtures(t)
        self.assertTrue(is_free(self.court, at(self.day, 14), at(self.day, 15)))
        self.assertTrue(is_free(self.court, at(self.day, 15), at(self.day, 16)))

    def test_tournament_bookings_earn_no_commission(self):
        """The venue organised this, so the platform takes nothing."""
        from apps.billing.models import CommissionEntry
        from apps.pricing.models import PriceRule

        PriceRule.objects.create(venue=self.venue, name="Flat", amount=Decimal("1000"))
        self.venue.commission_percent = Decimal("10")
        self.venue.save()

        t = self.make(teams=4)
        generate_fixtures(t)
        hold_court(t.matches.first(), self.court, at(self.day, 14))

        self.assertEqual(CommissionEntry.objects.count(), 0)


class AutoScheduleTests(TournamentBase):
    def test_matches_are_laid_onto_free_slots_in_order(self):
        t = self.make(teams=4)
        generate_fixtures(t)

        placed = auto_schedule(t, [self.court])
        self.assertEqual(placed, 3)

        scheduled = list(t.matches.order_by("starts_at"))
        self.assertTrue(all(m.starts_at for m in scheduled))
        # Consecutive, at the match length.
        gap = scheduled[1].starts_at - scheduled[0].starts_at
        self.assertEqual(gap, timedelta(minutes=t.match_minutes))

    def test_existing_bookings_are_worked_around(self):
        t = self.make(teams=4)
        generate_fixtures(t)
        # Take the venue's first slot before scheduling.
        create_booking(self.court, at(self.day, 6), at(self.day, 7), user=self.player)

        auto_schedule(t, [self.court])
        first = t.matches.exclude(starts_at=None).order_by("starts_at").first()
        self.assertGreaterEqual(timezone.localtime(first.starts_at).hour, 7)

    def test_byes_are_not_given_a_court(self):
        t = self.make(teams=5)
        generate_fixtures(t)
        auto_schedule(t, [self.court])

        for match in t.matches.filter(round_number=1):
            if match.is_bye:
                self.assertIsNone(match.booking_id)

    def test_scheduling_needs_a_court(self):
        t = self.make(teams=4)
        generate_fixtures(t)
        with self.assertRaises(ValidationError):
            auto_schedule(t, [])

    def test_rescheduling_is_idempotent(self):
        t = self.make(teams=4)
        generate_fixtures(t)
        auto_schedule(t, [self.court])
        # Everything already has a court, so a second run places nothing.
        self.assertEqual(auto_schedule(t, [self.court]), 0)


class TournamentValidationTests(TournamentBase):
    def test_end_cannot_precede_start(self):
        t = Tournament(
            venue=self.venue,
            sport=self.sport,
            name="Bad dates",
            starts_on=self.day,
            ends_on=self.day - timedelta(days=1),
        )
        with self.assertRaises(ValidationError):
            t.full_clean()

    def test_entries_must_close_before_it_starts(self):
        t = Tournament(
            venue=self.venue,
            sport=self.sport,
            name="Late entries",
            starts_on=self.day,
            registration_closes_on=self.day + timedelta(days=2),
        )
        with self.assertRaises(ValidationError):
            t.full_clean()

    def test_a_knockout_is_played_once_through(self):
        t = Tournament(
            venue=self.venue,
            sport=self.sport,
            name="Twice",
            starts_on=self.day,
            format=Format.KNOCKOUT,
            rounds=2,
        )
        with self.assertRaises(ValidationError):
            t.full_clean()

    def test_team_names_are_unique_within_a_tournament(self):
        t = self.make(teams=2)
        with self.assertRaises(Exception):
            Team.objects.create(
                tournament=t, name="Team A", captain_name="X", captain_phone="9802400009"
            )

    def test_fee_outstanding_only_counts_accepted_teams(self):
        t = self.make(teams=2)
        team = t.teams.first()
        self.assertEqual(team.fee_outstanding, Decimal("2000"))

        team.status = TeamStatus.REJECTED
        team.save()
        self.assertEqual(team.fee_outstanding, Decimal("0.00"))
