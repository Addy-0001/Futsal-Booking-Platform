from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import PlatformRole, User
from apps.accounts.serializers import issue_tokens
from apps.notifications.backends.locmem import outbox
from apps.notifications.models import Event, Notification
from apps.notifications.services import ensure_templates
from apps.venues.models import Sport, Venue

from .models import (
    FreeAgent,
    GameJoin,
    GameListing,
    JoinPolicy,
    JoinStatus,
    ListingStatus,
    SkillLevel,
)
from .services import expire_started_listings, join, leave

PW = "correct-horse-9"
LOCMEM = "apps.notifications.backends.locmem.LocMemBackend"


@override_settings(SMS_BACKEND=LOCMEM)
class BoardBase(TestCase):
    def setUp(self):
        outbox.clear()
        ensure_templates()

        self.sport = Sport.objects.create(name="Futsal")
        self.venue = Venue.objects.create(name="Bhaktapur Futsal")

        self.host = User.objects.create_user(
            phone="9802400001", password=PW, full_name="Sabin Gurung"
        )
        self.player = User.objects.create_user(
            phone="9802400002", password=PW, full_name="Prakriti Karki"
        )
        self.other = User.objects.create_user(
            phone="9741500001", password=PW, full_name="Bibek Thapa"
        )
        self.admin = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )

    def client_for(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return c

    def listing(self, **kw):
        return GameListing.objects.create(
            host=kw.pop("host", self.host),
            sport=self.sport,
            title=kw.pop("title", "Need 2 for Friday"),
            venue=kw.pop("venue", self.venue),
            starts_at=kw.pop("starts_at", timezone.now() + timedelta(days=2)),
            spots_needed=kw.pop("spots_needed", 2),
            cost_per_head=kw.pop("cost_per_head", Decimal("250")),
            **kw,
        )


class ListingModelTests(BoardBase):
    def test_a_listing_needs_a_venue_or_an_area(self):
        bad = GameListing(
            host=self.host,
            sport=self.sport,
            title="Somewhere",
            starts_at=timezone.now() + timedelta(days=1),
        )
        with self.assertRaises(ValidationError):
            bad.full_clean()

    def test_area_is_enough_when_the_venue_is_not_on_booksal(self):
        ok = GameListing(
            host=self.host,
            sport=self.sport,
            title="Street game",
            area="Koteshwor",
            starts_at=timezone.now() + timedelta(days=1),
        )
        ok.full_clean()
        self.assertEqual(ok.where, "Koteshwor")

    def test_spots_left_counts_only_joined_players(self):
        listing = self.listing(spots_needed=3)
        join(listing, self.player)
        self.assertEqual(listing.spots_left, 2)

    def test_filling_the_last_spot_marks_it_full(self):
        listing = self.listing(spots_needed=1)
        join(listing, self.player)
        listing.refresh_from_db()
        self.assertEqual(listing.status, ListingStatus.FULL)

    def test_someone_leaving_reopens_it(self):
        listing = self.listing(spots_needed=1)
        entry = join(listing, self.player)
        leave(entry)
        listing.refresh_from_db()
        self.assertEqual(listing.status, ListingStatus.OPEN)


class JoinTests(BoardBase):
    def test_instant_join_puts_the_player_straight_in(self):
        listing = self.listing()
        entry = join(listing, self.player)
        self.assertEqual(entry.status, JoinStatus.JOINED)

    def test_approval_join_waits_for_the_host(self):
        listing = self.listing(join_policy=JoinPolicy.APPROVAL)
        entry = join(listing, self.player)
        self.assertEqual(entry.status, JoinStatus.PENDING)
        # A pending player does not take a spot yet.
        self.assertEqual(listing.spots_left, 2)

    def test_the_host_cannot_join_their_own_game(self):
        listing = self.listing()
        with self.assertRaises(ValidationError):
            join(listing, self.host)

    def test_joining_twice_is_refused(self):
        listing = self.listing()
        join(listing, self.player)
        with self.assertRaises(ValidationError):
            join(listing, self.player)

    def test_a_full_game_takes_nobody(self):
        listing = self.listing(spots_needed=1)
        join(listing, self.player)
        with self.assertRaises(ValidationError):
            join(listing, self.other)

    def test_a_game_that_kicked_off_takes_nobody(self):
        listing = self.listing(starts_at=timezone.now() - timedelta(minutes=1))
        with self.assertRaises(ValidationError):
            join(listing, self.player)

    def test_rejoining_after_pulling_out_reuses_the_same_row(self):
        listing = self.listing()
        entry = join(listing, self.player)
        leave(entry)
        again = join(listing, self.player)

        self.assertEqual(again.id, entry.id)
        self.assertEqual(GameJoin.objects.filter(listing=listing).count(), 1)

    def test_a_declined_player_can_try_again(self):
        from .services import decide

        listing = self.listing(join_policy=JoinPolicy.APPROVAL)
        entry = join(listing, self.player)
        decide(entry, False)
        again = join(listing, self.player)
        self.assertEqual(again.status, JoinStatus.PENDING)


class ApprovalTests(BoardBase):
    def setUp(self):
        super().setUp()
        self.listing_obj = self.listing(join_policy=JoinPolicy.APPROVAL, spots_needed=1)
        self.entry = join(self.listing_obj, self.player)

    def test_accepting_puts_them_in_and_fills_the_game(self):
        from .services import decide

        decide(self.entry, True)
        self.listing_obj.refresh_from_db()
        self.assertEqual(self.entry.status, JoinStatus.JOINED)
        self.assertEqual(self.listing_obj.status, ListingStatus.FULL)

    def test_declining_leaves_the_spot_open(self):
        from .services import decide

        decide(self.entry, False)
        self.listing_obj.refresh_from_db()
        self.assertEqual(self.listing_obj.status, ListingStatus.OPEN)

    def test_cannot_accept_into_a_full_game(self):
        from .services import decide

        second = join(self.listing_obj, self.other)
        decide(self.entry, True)
        with self.assertRaises(ValidationError):
            decide(second, True)


class NotificationTests(BoardBase):
    def test_the_host_is_told_when_someone_joins(self):
        listing = self.listing()
        join(listing, self.player)

        message = Notification.objects.get(event=Event.GAME_JOINED)
        self.assertEqual(message.to_phone, self.host.phone)
        self.assertIn("Prakriti Karki", message.body)

    def test_an_approval_game_sends_a_request_instead(self):
        listing = self.listing(join_policy=JoinPolicy.APPROVAL)
        join(listing, self.player)
        self.assertTrue(Notification.objects.filter(event=Event.GAME_JOIN_REQUEST).exists())

    def test_the_player_is_told_when_accepted(self):
        from .services import decide

        listing = self.listing(join_policy=JoinPolicy.APPROVAL)
        decide(join(listing, self.player), True)

        message = Notification.objects.get(event=Event.GAME_JOIN_APPROVED)
        self.assertEqual(message.to_phone, self.player.phone)

    def test_the_host_is_told_when_someone_pulls_out(self):
        listing = self.listing()
        leave(join(listing, self.player))
        message = Notification.objects.get(event=Event.GAME_LEFT)
        self.assertEqual(message.to_phone, self.host.phone)

    def test_the_player_is_told_when_removed(self):
        listing = self.listing()
        leave(join(listing, self.player), removed_by_host=True)
        message = Notification.objects.get(event=Event.GAME_REMOVED)
        self.assertEqual(message.to_phone, self.player.phone)


class ExpiryTests(BoardBase):
    def test_the_sweeper_closes_games_that_kicked_off(self):
        past = self.listing(starts_at=timezone.now() - timedelta(minutes=5))
        future = self.listing(title="Later", starts_at=timezone.now() + timedelta(days=1))

        self.assertEqual(expire_started_listings(), 1)
        past.refresh_from_db()
        future.refresh_from_db()
        self.assertEqual(past.status, ListingStatus.EXPIRED)
        self.assertEqual(future.status, ListingStatus.OPEN)

    def test_the_sweeper_leaves_closed_games_alone(self):
        listing = self.listing(starts_at=timezone.now() - timedelta(minutes=5))
        listing.status = ListingStatus.CLOSED
        listing.save()

        expire_started_listings()
        listing.refresh_from_db()
        self.assertEqual(listing.status, ListingStatus.CLOSED)


class ApiTests(BoardBase):
    def test_the_board_is_public(self):
        self.listing()
        r = APIClient().get("/api/games/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data), 1)

    def test_an_anonymous_browser_never_sees_a_phone_number(self):
        """The number is on the listing for players, not for scrapers."""
        self.listing()
        r = APIClient().get("/api/games/")
        self.assertEqual(r.data[0]["host_phone"], "")

    def test_a_signed_in_player_sees_the_host_number(self):
        self.listing()
        r = self.client_for(self.player).get("/api/games/")
        self.assertEqual(r.data[0]["host_phone"], self.host.phone)

    def test_past_games_are_hidden_by_default(self):
        self.listing(starts_at=timezone.now() - timedelta(days=1))
        self.assertEqual(len(APIClient().get("/api/games/").data), 0)

    def test_posting_a_game_requires_signing_in(self):
        r = APIClient().post(
            "/api/games/",
            {
                "title": "Need one",
                "sport": self.sport.pk,
                "area": "Koteshwor",
                "starts_at": (timezone.now() + timedelta(days=1)).isoformat(),
            },
            format="json",
        )
        self.assertEqual(r.status_code, 401)

    def test_a_player_posts_and_hosts_a_game(self):
        r = self.client_for(self.host).post(
            "/api/games/",
            {
                "title": "Need 2 for Friday",
                "sport": self.sport.pk,
                "venue": self.venue.pk,
                "starts_at": (timezone.now() + timedelta(days=2)).isoformat(),
                "spots_needed": 2,
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(GameListing.objects.get().host, self.host)

    def test_a_listing_without_a_place_is_refused(self):
        r = self.client_for(self.host).post(
            "/api/games/",
            {
                "title": "Nowhere",
                "sport": self.sport.pk,
                "starts_at": (timezone.now() + timedelta(days=1)).isoformat(),
            },
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_only_the_host_can_edit_their_listing(self):
        listing = self.listing()
        r = self.client_for(self.player).patch(
            f"/api/games/{listing.pk}/", {"title": "Hijacked"}, format="json"
        )
        self.assertEqual(r.status_code, 403)

    def test_joining_and_leaving_through_the_api(self):
        listing = self.listing()
        c = self.client_for(self.player)

        r = c.post(f"/api/games/{listing.pk}/join/")
        self.assertEqual(r.status_code, 201, r.data)

        r = c.post(f"/api/games/{listing.pk}/leave/")
        self.assertEqual(r.data["status"], JoinStatus.WITHDRAWN)

    def test_my_join_tells_the_viewer_where_they_stand(self):
        listing = self.listing()
        c = self.client_for(self.player)
        c.post(f"/api/games/{listing.pk}/join/")

        r = c.get("/api/games/")
        self.assertEqual(r.data[0]["my_join"]["status"], JoinStatus.JOINED)
        # Someone else sees nothing of the sort.
        other = self.client_for(self.other).get("/api/games/")
        self.assertIsNone(other.data[0]["my_join"])

    def test_only_the_host_sees_who_is_waiting(self):
        listing = self.listing(join_policy=JoinPolicy.APPROVAL)
        self.client_for(self.player).post(f"/api/games/{listing.pk}/join/")

        as_host = self.client_for(self.host).get(f"/api/games/{listing.pk}/")
        self.assertEqual(len(as_host.data["players"]), 1)

        as_other = self.client_for(self.other).get(f"/api/games/{listing.pk}/")
        self.assertEqual(len(as_other.data["players"]), 0)

    def test_a_joined_player_and_the_host_can_see_each_other(self):
        listing = self.listing()
        self.client_for(self.player).post(f"/api/games/{listing.pk}/join/")

        as_host = self.client_for(self.host).get(f"/api/games/{listing.pk}/")
        self.assertEqual(as_host.data["players"][0]["player_phone"], self.player.phone)

        # A bystander sees the name but not the number.
        as_other = self.client_for(self.other).get(f"/api/games/{listing.pk}/")
        self.assertEqual(as_other.data["players"][0]["player_name"], "Prakriti Karki")
        self.assertEqual(as_other.data["players"][0]["player_phone"], "")

    def test_only_the_host_can_decide(self):
        listing = self.listing(join_policy=JoinPolicy.APPROVAL)
        entry_id = self.client_for(self.player).post(
            f"/api/games/{listing.pk}/join/"
        ).data["id"]

        r = self.client_for(self.other).post(
            f"/api/games/{listing.pk}/decide/",
            {"join": entry_id, "decision": "accept"},
            format="json",
        )
        self.assertEqual(r.status_code, 403)

    def test_host_accepts_through_the_api(self):
        listing = self.listing(join_policy=JoinPolicy.APPROVAL)
        entry_id = self.client_for(self.player).post(
            f"/api/games/{listing.pk}/join/"
        ).data["id"]

        r = self.client_for(self.host).post(
            f"/api/games/{listing.pk}/decide/",
            {"join": entry_id, "decision": "accept"},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["status"], JoinStatus.JOINED)

    def test_mine_separates_hosting_from_joined(self):
        mine = self.listing()
        theirs = self.listing(host=self.other, title="Their game")
        self.client_for(self.host).post(f"/api/games/{theirs.pk}/join/")

        r = self.client_for(self.host).get("/api/games/mine/")
        self.assertEqual([g["id"] for g in r.data["hosting"]], [mine.pk])
        self.assertEqual([g["id"] for g in r.data["joined"]], [theirs.pk])

    def test_closing_a_listing(self):
        listing = self.listing()
        r = self.client_for(self.host).post(f"/api/games/{listing.pk}/close/")
        self.assertEqual(r.data["status"], ListingStatus.CLOSED)


class FreeAgentTests(BoardBase):
    def profile(self, user=None):
        agent = FreeAgent.objects.create(
            player=user or self.player,
            areas="Bhaktapur, Thimi",
            availability="Tue and Thu evenings",
            position="Defence",
            level=SkillLevel.CASUAL,
        )
        agent.sports.add(self.sport)
        return agent

    def test_the_board_is_public_but_numbers_are_not(self):
        self.profile()
        r = APIClient().get("/api/free-agents/")
        self.assertEqual(len(r.data), 1)
        self.assertEqual(r.data[0]["player_phone"], "")

    def test_a_signed_in_host_sees_the_number(self):
        self.profile()
        r = self.client_for(self.host).get("/api/free-agents/")
        self.assertEqual(r.data[0]["player_phone"], self.player.phone)

    def test_a_player_creates_their_profile_through_me(self):
        r = self.client_for(self.player).put(
            "/api/free-agents/me/",
            {
                "areas": "Koteshwor",
                "availability": "Weekends",
                "sports": [self.sport.pk],
                "level": SkillLevel.INTERMEDIATE,
            },
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(FreeAgent.objects.get().player, self.player)

    def test_putting_again_updates_rather_than_duplicating(self):
        c = self.client_for(self.player)
        body = {"areas": "Koteshwor", "availability": "Weekends", "sports": [self.sport.pk]}
        c.put("/api/free-agents/me/", body, format="json")
        c.put("/api/free-agents/me/", {**body, "areas": "Bhaktapur"}, format="json")

        self.assertEqual(FreeAgent.objects.count(), 1)
        self.assertEqual(FreeAgent.objects.get().areas, "Bhaktapur")

    def test_me_returns_nothing_before_a_profile_exists(self):
        r = self.client_for(self.player).get("/api/free-agents/me/")
        self.assertIsNone(r.data)

    def test_deleting_removes_the_profile(self):
        self.profile()
        r = self.client_for(self.player).delete("/api/free-agents/me/")
        self.assertEqual(r.status_code, 204)
        self.assertEqual(FreeAgent.objects.count(), 0)

    def test_inactive_profiles_are_hidden(self):
        agent = self.profile()
        agent.is_active = False
        agent.save()
        self.assertEqual(len(APIClient().get("/api/free-agents/").data), 0)

    def test_a_deactivated_account_drops_off_the_board(self):
        self.profile()
        self.player.is_active = False
        self.player.save()
        self.assertEqual(len(APIClient().get("/api/free-agents/").data), 0)


class ModerationTests(BoardBase):
    def test_an_operator_sees_everything_including_expired(self):
        self.listing(starts_at=timezone.now() - timedelta(days=1))
        r = self.client_for(self.admin).get("/api/platform/games/")
        self.assertEqual(len(r.data), 1)

    def test_takedown_closes_a_listing_and_is_audited(self):
        from apps.platformops.models import AuditEvent

        listing = self.listing()
        r = self.client_for(self.admin).post(
            f"/api/platform/games/{listing.pk}/takedown/",
            {"reason": "Abusive wording"},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        listing.refresh_from_db()
        self.assertEqual(listing.status, ListingStatus.CLOSED)

        event = AuditEvent.objects.get(action="listing.takedown")
        self.assertIn("Abusive wording", event.summary)

    def test_players_cannot_moderate(self):
        self.assertEqual(
            self.client_for(self.player).get("/api/platform/games/").status_code, 403
        )
