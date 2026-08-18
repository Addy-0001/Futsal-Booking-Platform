from datetime import time
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Membership, PlatformRole, User, VenueRole
from apps.accounts.serializers import issue_tokens
from apps.notifications.services import ensure_templates
from apps.pricing.models import PriceRule
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .models import RegularStatus
from .services import HORIZON_WEEKS

PW = "correct-horse-9"


class ApiBase(TestCase):
    def setUp(self):
        ensure_templates()
        self.sport = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(name="Bhaktapur Futsal")
        for wd in range(7):
            OpeningHours.objects.create(
                venue=self.venue, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        self.court = Court.objects.create(venue=self.venue, sport=self.sport, name="Full Pitch")
        PriceRule.objects.create(venue=self.venue, kind="base", amount=Decimal("1500"))

        self.owner = User.objects.create_user(phone="9841100001", password=PW)
        self.staff = User.objects.create_user(phone="9861300002", password=PW)
        self.player = User.objects.create_user(phone="9802400001", password=PW)
        self.outsider = User.objects.create_user(phone="9741500001", password=PW)
        Membership.objects.create(user=self.owner, venue=self.venue, role=VenueRole.OWNER)
        Membership.objects.create(user=self.staff, venue=self.venue, role=VenueRole.STAFF)

    def client_for(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return c

    def admin_url(self, path):
        return f"/api/admin/venues/{self.venue.pk}/{path}"

    def ask(self, client=None, **kw):
        body = {
            "court": self.court.pk,
            "weekday": 2,
            "start_time": "19:00",
            "end_time": "20:00",
            "message": "Same crowd every week.",
            **kw,
        }
        return (client or self.client_for(self.player)).post(
            "/api/regulars/", body, format="json"
        )


class PlayerRequestTests(ApiBase):
    def test_a_player_can_ask_for_a_standing_slot(self):
        r = self.ask()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["status"], RegularStatus.PENDING)
        self.assertEqual(r.data["weekday_name"], "Wednesday")

    def test_asking_requires_signing_in(self):
        r = APIClient().post("/api/regulars/", {}, format="json")
        self.assertEqual(r.status_code, 401)

    def test_the_same_slot_cannot_be_asked_for_twice(self):
        self.ask()
        r = self.ask()
        self.assertEqual(r.status_code, 400)

    def test_a_slot_outside_opening_hours_is_refused(self):
        r = self.ask(start_time="23:00", end_time="23:30")
        self.assertEqual(r.status_code, 400)

    def test_a_player_only_sees_their_own(self):
        self.ask()
        r = self.client_for(self.outsider).get("/api/regulars/")
        self.assertEqual(r.data, [])

    def test_a_player_can_give_up_their_regular(self):
        created = self.ask()
        self.client_for(self.owner).post(
            self.admin_url(f"regulars/{created.data['id']}/approve/"), {}, format="json"
        )

        r = self.client_for(self.player).post(f"/api/regulars/{created.data['id']}/cancel/")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["released"], HORIZON_WEEKS)
        self.assertEqual(r.data["regular"]["status"], RegularStatus.ENDED)

    def test_upcoming_weeks_are_listed(self):
        created = self.ask()
        self.client_for(self.owner).post(
            self.admin_url(f"regulars/{created.data['id']}/approve/"), {}, format="json"
        )

        r = self.client_for(self.player).get(f"/api/regulars/{created.data['id']}/")
        self.assertEqual(len(r.data["weeks"]), HORIZON_WEEKS)


class VenueDecisionTests(ApiBase):
    def setUp(self):
        super().setUp()
        self.regular_id = self.ask().data["id"]

    def test_the_owner_sees_the_request(self):
        r = self.client_for(self.owner).get(self.admin_url("regulars/?status=pending"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data), 1)
        self.assertEqual(r.data[0]["who"], self.player.phone)

    def test_approving_books_the_horizon(self):
        r = self.client_for(self.owner).post(
            self.admin_url(f"regulars/{self.regular_id}/approve/"), {}, format="json"
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["booked"], HORIZON_WEEKS)
        self.assertEqual(r.data["regular"]["status"], RegularStatus.ACTIVE)
        self.assertEqual(len(r.data["regular"]["weeks"]), HORIZON_WEEKS)

    def test_approving_can_set_a_negotiated_rate(self):
        r = self.client_for(self.owner).post(
            self.admin_url(f"regulars/{self.regular_id}/approve/"),
            {"rate": "1200"},
            format="json",
        )
        self.assertEqual(r.data["regular"]["rate"], "1200.00")
        self.assertEqual(r.data["regular"]["weeks"][0]["price"], "1200.00")

    def test_rejecting_records_the_reason(self):
        r = self.client_for(self.owner).post(
            self.admin_url(f"regulars/{self.regular_id}/reject/"),
            {"reason": "That slot is a school booking."},
            format="json",
        )
        self.assertEqual(r.data["regular"]["status"], RegularStatus.REJECTED)
        self.assertIn("school", r.data["regular"]["decision_note"])

    def test_ending_frees_the_weeks(self):
        c = self.client_for(self.owner)
        c.post(self.admin_url(f"regulars/{self.regular_id}/approve/"), {}, format="json")

        r = c.post(
            self.admin_url(f"regulars/{self.regular_id}/end/"),
            {"reason": "Resurfacing."},
            format="json",
        )
        self.assertEqual(r.data["released"], HORIZON_WEEKS)

    def test_topping_up_is_idempotent(self):
        c = self.client_for(self.owner)
        c.post(self.admin_url(f"regulars/{self.regular_id}/approve/"), {}, format="json")

        r = c.post(self.admin_url(f"regulars/{self.regular_id}/top-up/"))
        self.assertEqual(r.data["booked"], 0)

    def test_staff_cannot_agree_a_standing_rate(self):
        # A regular is a commercial arrangement, so it sits with owners and
        # managers, next to pricing.
        r = self.client_for(self.staff).get(self.admin_url("regulars/"))
        self.assertEqual(r.status_code, 403)

    def test_an_outsider_gets_nothing(self):
        r = self.client_for(self.outsider).get(self.admin_url("regulars/"))
        self.assertEqual(r.status_code, 403)

    def test_a_venue_can_arrange_one_at_the_counter(self):
        r = self.client_for(self.owner).post(
            self.admin_url("regulars/"),
            {
                "court": self.court.pk,
                "guest_name": "Ramesh",
                "guest_phone": "9802400055",
                "weekday": 4,
                "start_time": "07:00",
                "end_time": "08:00",
                "starts_on": "2026-08-18",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["status"], RegularStatus.ACTIVE)


class PlatformTests(ApiBase):
    def setUp(self):
        super().setUp()
        self.boss = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )
        self.regular_id = self.ask().data["id"]

    def test_an_operator_sees_every_venues_regulars(self):
        r = self.client_for(self.boss).get("/api/platform/regulars/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data), 1)

    def test_an_operator_can_settle_a_dispute_without_a_venue_login(self):
        r = self.client_for(self.boss).post(
            f"/api/platform/regulars/{self.regular_id}/approve/", {}, format="json"
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["booked"], HORIZON_WEEKS)

    def test_platform_actions_are_audited(self):
        from apps.platformops.models import AuditEvent

        self.client_for(self.boss).post(
            f"/api/platform/regulars/{self.regular_id}/approve/", {}, format="json"
        )
        self.assertTrue(AuditEvent.objects.filter(action="regular.approve").exists())

    def test_a_player_cannot_reach_the_platform_list(self):
        r = self.client_for(self.player).get("/api/platform/regulars/")
        self.assertEqual(r.status_code, 403)
