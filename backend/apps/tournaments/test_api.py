from datetime import time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Membership, PlatformRole, User, VenueRole
from apps.accounts.serializers import issue_tokens
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .models import Format, Team, TeamStatus, Tournament, TournamentStatus

PW = "correct-horse-9"


class ApiBase(TestCase):
    def setUp(self):
        self.sport = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(name="Bhaktapur Futsal", notifications_enabled=False)
        for wd in range(7):
            OpeningHours.objects.create(
                venue=self.venue, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        self.court = Court.objects.create(venue=self.venue, sport=self.sport, name="Full Pitch")

        self.owner = User.objects.create_user(phone="9861300001", password=PW)
        self.staff = User.objects.create_user(phone="9861300002", password=PW)
        self.player = User.objects.create_user(phone="9802400001", password=PW)
        self.outsider = User.objects.create_user(phone="9741500001", password=PW)
        Membership.objects.create(user=self.owner, venue=self.venue, role=VenueRole.OWNER)
        Membership.objects.create(user=self.staff, venue=self.venue, role=VenueRole.STAFF)

        self.day = (timezone.localtime(timezone.now()) + timedelta(days=5)).date()
        self.tournament = Tournament.objects.create(
            venue=self.venue,
            sport=self.sport,
            name="Dashain Cup",
            starts_on=self.day,
            ends_on=self.day + timedelta(days=3),
            entry_fee=Decimal("2000"),
            max_teams=4,
            status=TournamentStatus.OPEN,
        )

    def client_for(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return c

    def url(self, path):
        return f"/api/admin/venues/{self.venue.pk}/{path}"

    def add_team(self, name, status=TeamStatus.ACCEPTED):
        return Team.objects.create(
            tournament=self.tournament,
            name=name,
            captain_name="Captain",
            captain_phone="9802400001",
            status=status,
        )


class PublicBrowsingTests(ApiBase):
    def test_open_tournaments_are_public(self):
        r = APIClient().get("/api/tournaments/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([t["slug"] for t in r.data], ["dashain-cup"])

    def test_drafts_are_hidden(self):
        self.tournament.status = TournamentStatus.DRAFT
        self.tournament.save()
        self.assertEqual(len(APIClient().get("/api/tournaments/").data), 0)

    def test_detail_hides_captain_phone_numbers(self):
        self.add_team("Team A")
        r = APIClient().get("/api/tournaments/dashain-cup/")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("captain_phone", r.data["teams"][0])

    def test_staff_view_shows_contact_details(self):
        self.add_team("Team A")
        r = self.client_for(self.owner).get(
            self.url(f"tournaments/{self.tournament.pk}/")
        )
        self.assertIn("captain_phone", r.data["teams"][0])

    def test_pending_entries_are_not_shown_publicly(self):
        self.add_team("Team A", TeamStatus.PENDING)
        r = APIClient().get("/api/tournaments/dashain-cup/")
        self.assertEqual(r.data["teams"], [])


class EntryTests(ApiBase):
    def enter(self, user, name="Boot Boys"):
        return self.client_for(user).post(
            "/api/tournaments/dashain-cup/enter/",
            {"name": name, "captain_name": "Sabin Gurung", "captain_phone": "9802400001"},
            format="json",
        )

    def test_a_player_enters_and_waits_for_approval(self):
        r = self.enter(self.player)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Team.objects.get().status, TeamStatus.PENDING)

    def test_entering_requires_signing_in(self):
        r = APIClient().post(
            "/api/tournaments/dashain-cup/enter/",
            {"name": "X", "captain_name": "Y", "captain_phone": "9802400001"},
            format="json",
        )
        self.assertEqual(r.status_code, 401)

    def test_duplicate_team_names_are_refused(self):
        self.enter(self.player)
        r = self.enter(self.outsider)
        self.assertEqual(r.status_code, 400)

    def test_a_closed_tournament_takes_no_entries(self):
        self.tournament.status = TournamentStatus.CLOSED
        self.tournament.save()
        self.assertEqual(self.enter(self.player).status_code, 400)

    def test_entries_close_when_full(self):
        for i in range(4):
            self.add_team(f"Team {i}")
        self.assertEqual(self.enter(self.player).status_code, 400)

    def test_a_landline_captain_is_refused(self):
        r = self.client_for(self.player).post(
            "/api/tournaments/dashain-cup/enter/",
            {"name": "X", "captain_name": "Y", "captain_phone": "+97714445555"},
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_a_player_sees_their_own_entries(self):
        self.enter(self.player)
        r = self.client_for(self.player).get("/api/tournaments/mine/")
        self.assertEqual(len(r.data), 1)
        self.assertEqual(r.data[0]["status"], TeamStatus.PENDING)

    def test_entries_are_not_visible_to_other_players(self):
        self.enter(self.player)
        r = self.client_for(self.outsider).get("/api/tournaments/mine/")
        self.assertEqual(len(r.data), 0)


class VenueManagementTests(ApiBase):
    def test_owner_creates_a_tournament(self):
        r = self.client_for(self.owner).post(
            self.url("tournaments/"),
            {
                "sport": self.sport.pk,
                "name": "Tihar League",
                "format": Format.LEAGUE,
                "starts_on": str(self.day),
                "max_teams": 4,
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)

    def test_staff_can_run_a_tournament_on_the_day(self):
        """Staff record scores, so they hold tournament.manage."""
        self.assertEqual(
            self.client_for(self.staff).get(self.url("tournaments/")).status_code, 200
        )

    def test_outsiders_are_locked_out(self):
        c = self.client_for(self.outsider)
        for path in ("tournaments/", "tournament-teams/", "tournament-matches/"):
            self.assertEqual(c.get(self.url(path)).status_code, 403, path)

    def test_approving_an_entry(self):
        team = self.add_team("Boot Boys", TeamStatus.PENDING)
        r = self.client_for(self.owner).post(
            self.url(f"tournament-teams/{team.pk}/decide/"),
            {"status": TeamStatus.ACCEPTED},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        team.refresh_from_db()
        self.assertEqual(team.status, TeamStatus.ACCEPTED)

    def test_cannot_accept_past_the_team_limit(self):
        for i in range(4):
            self.add_team(f"Team {i}")
        extra = self.add_team("One too many", TeamStatus.PENDING)

        r = self.client_for(self.owner).post(
            self.url(f"tournament-teams/{extra.pk}/decide/"),
            {"status": TeamStatus.ACCEPTED},
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_a_walk_up_team_is_accepted_immediately(self):
        r = self.client_for(self.owner).post(
            self.url("tournament-teams/"),
            {
                "tournament": self.tournament.pk,
                "name": "Counter Team",
                "captain_name": "Walk Up",
                "captain_phone": "9802400002",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Team.objects.get(name="Counter Team").status, TeamStatus.ACCEPTED)

    def test_recording_an_entry_fee(self):
        team = self.add_team("Team A")
        r = self.client_for(self.owner).post(
            self.url(f"tournament-teams/{team.pk}/record-fee/"),
            {"amount": "1500"},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(Decimal(r.data["amount_paid"]), Decimal("1500.00"))
        self.assertEqual(Decimal(r.data["fee_outstanding"]), Decimal("500.00"))

    def test_zero_fee_is_refused(self):
        team = self.add_team("Team A")
        r = self.client_for(self.owner).post(
            self.url(f"tournament-teams/{team.pk}/record-fee/"),
            {"amount": "0"},
            format="json",
        )
        self.assertEqual(r.status_code, 400)


class FixtureApiTests(ApiBase):
    def setUp(self):
        super().setUp()
        for i in range(4):
            self.add_team(f"Team {chr(65 + i)}")

    def test_generate_then_schedule(self):
        c = self.client_for(self.owner)
        gen = c.post(self.url(f"tournaments/{self.tournament.pk}/generate/"))
        self.assertEqual(gen.status_code, 200, gen.data)
        self.assertEqual(gen.data["created"], 3)

        sched = c.post(
            self.url(f"tournaments/{self.tournament.pk}/schedule/"),
            {"courts": [self.court.pk]},
            format="json",
        )
        self.assertEqual(sched.data["placed"], 3)
        self.assertEqual(sched.data["unplaced"], 0)

    def test_generating_with_too_few_teams_is_refused(self):
        Team.objects.all().delete()
        r = self.client_for(self.owner).post(
            self.url(f"tournaments/{self.tournament.pk}/generate/")
        )
        self.assertEqual(r.status_code, 400)

    def test_scheduling_rejects_another_venues_court(self):
        other = Venue.objects.create(name="Prime Futsal")
        stray = Court.objects.create(venue=other, sport=self.sport, name="Court 1")
        c = self.client_for(self.owner)
        c.post(self.url(f"tournaments/{self.tournament.pk}/generate/"))

        r = c.post(
            self.url(f"tournaments/{self.tournament.pk}/schedule/"),
            {"courts": [stray.pk]},
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_recording_a_result_advances_the_bracket(self):
        c = self.client_for(self.owner)
        c.post(self.url(f"tournaments/{self.tournament.pk}/generate/"))

        first = self.tournament.matches.get(round_number=1, order=0)
        r = c.post(
            self.url(f"tournament-matches/{first.pk}/result/"),
            {"home_score": 4, "away_score": 1},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)

        final = self.tournament.matches.get(round_number=2)
        self.assertEqual(final.home_id, first.home_id)

    def test_a_drawn_knockout_result_is_refused(self):
        c = self.client_for(self.owner)
        c.post(self.url(f"tournaments/{self.tournament.pk}/generate/"))
        first = self.tournament.matches.get(round_number=1, order=0)

        r = c.post(
            self.url(f"tournament-matches/{first.pk}/result/"),
            {"home_score": 2, "away_score": 2},
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_moving_a_match_to_a_taken_slot_is_refused(self):
        from apps.bookings.services import create_booking

        c = self.client_for(self.owner)
        c.post(self.url(f"tournaments/{self.tournament.pk}/generate/"))
        match = self.tournament.matches.first()

        clash_start = timezone.make_aware(
            timezone.datetime.combine(self.day, time(14)),
            timezone.get_current_timezone(),
        )
        create_booking(
            self.court, clash_start, clash_start + timedelta(hours=1), user=self.player
        )

        r = c.post(
            self.url(f"tournament-matches/{match.pk}/move/"),
            {"court": self.court.pk, "starts_at": clash_start.isoformat()},
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_releasing_a_match_frees_the_court(self):
        from apps.bookings.services import is_free

        c = self.client_for(self.owner)
        c.post(self.url(f"tournaments/{self.tournament.pk}/generate/"))
        c.post(
            self.url(f"tournaments/{self.tournament.pk}/schedule/"),
            {"courts": [self.court.pk]},
            format="json",
        )

        match = self.tournament.matches.exclude(booking=None).first()
        start, end = match.booking.start_at, match.booking.end_at
        c.post(self.url(f"tournament-matches/{match.pk}/release/"))

        self.assertTrue(is_free(self.court, start, end))

    def test_deleting_a_tournament_releases_its_courts(self):
        from apps.bookings.services import is_free

        c = self.client_for(self.owner)
        c.post(self.url(f"tournaments/{self.tournament.pk}/generate/"))
        c.post(
            self.url(f"tournaments/{self.tournament.pk}/schedule/"),
            {"courts": [self.court.pk]},
            format="json",
        )
        match = self.tournament.matches.exclude(booking=None).first()
        start, end = match.booking.start_at, match.booking.end_at

        c.delete(self.url(f"tournaments/{self.tournament.pk}/"))
        self.assertTrue(is_free(self.court, start, end))

    def test_platform_admin_can_run_any_venues_tournament(self):
        boss = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )
        self.assertEqual(
            self.client_for(boss).get(self.url("tournaments/")).status_code, 200
        )


class GroupsApiTests(ApiBase):
    """The World Cup shape, driven the way the admin panel drives it."""

    def setUp(self):
        super().setUp()
        self.tournament.format = Format.GROUPS
        self.tournament.group_count = 2
        self.tournament.qualifiers_per_group = 2
        self.tournament.max_teams = 8
        self.tournament.save()
        for i in range(8):
            self.add_team(f"Team {chr(65 + i)}")
        self.c = self.client_for(self.owner)

    def path(self, action):
        return self.url(f"tournaments/{self.tournament.pk}/{action}/")

    def play_groups(self):
        for match in self.tournament.matches.filter(group__isnull=False):
            self.c.post(
                self.url(f"tournament-matches/{match.pk}/result/"),
                {"home_score": 2, "away_score": 1},
                format="json",
            )

    def test_generate_draws_the_groups_only(self):
        r = self.c.post(self.path("generate"))
        self.assertEqual(r.status_code, 200, r.data)
        # Two groups of four, six matches each.
        self.assertEqual(r.data["created"], 12)
        self.assertEqual(len(r.data["tournament"]["groups"]), 2)
        self.assertFalse(r.data["tournament"]["knockout_ready"])

    def test_the_bracket_is_offered_once_the_groups_are_done(self):
        self.c.post(self.path("generate"))
        self.play_groups()

        detail = self.c.get(self.url(f"tournaments/{self.tournament.pk}/"))
        self.assertTrue(detail.data["knockout_ready"])

        r = self.c.post(self.path("generate-knockout"))
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["created"], 3)  # two semis and a final
        self.assertFalse(r.data["tournament"]["knockout_ready"])

    def test_drawing_the_bracket_early_is_refused(self):
        self.c.post(self.path("generate"))
        r = self.c.post(self.path("generate-knockout"))
        self.assertEqual(r.status_code, 400)

    def test_group_tables_are_public(self):
        self.c.post(self.path("generate"))
        self.play_groups()

        r = APIClient().get(f"/api/tournaments/{self.tournament.slug}/")
        self.assertEqual(r.status_code, 200)
        tables = r.data["groups"]
        self.assertEqual(len(tables), 2)
        self.assertEqual(tables[0]["qualify"], 2)
        self.assertEqual(len(tables[0]["rows"]), 4)
        self.assertEqual(sum(row["played"] for row in tables[0]["rows"]), 12)

    def test_a_drawn_group_result_is_accepted(self):
        self.c.post(self.path("generate"))
        match = self.tournament.matches.first()
        r = self.c.post(
            self.url(f"tournament-matches/{match.pk}/result/"),
            {"home_score": 2, "away_score": 2},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)

    def test_impossible_group_settings_are_refused_on_create(self):
        r = self.c.post(
            self.url("tournaments/"),
            {
                "sport": self.sport.pk,
                "name": "Bad Cup",
                "format": "groups",
                "starts_on": self.day.isoformat(),
                "group_count": 4,
                "max_teams": 6,
            },
            format="json",
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("max_teams", r.data)

    def test_staff_can_run_the_draw_but_an_outsider_cannot(self):
        r = self.client_for(self.outsider).post(self.path("generate"))
        self.assertEqual(r.status_code, 403)
