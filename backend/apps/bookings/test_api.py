from datetime import datetime, time, timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Membership, PlatformRole, User, VenueRole
from apps.accounts.serializers import issue_tokens
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .models import Booking, Status

PW = "correct-horse-9"


def at(d, hour):
    return timezone.make_aware(
        datetime.combine(d, time(hour)), timezone.get_current_timezone()
    )


class ApiBase(TestCase):
    def setUp(self):
        self.futsal = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(name="Bhaktapur Futsal", city="Bhaktapur")
        for wd in range(7):
            OpeningHours.objects.create(
                venue=self.venue, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        self.full = Court.objects.create(
            venue=self.venue, sport=self.futsal, name="Full pitch", format="7-a-side"
        )
        self.half_a = Court.objects.create(
            venue=self.venue, sport=self.futsal, name="Half A", parent=self.full
        )
        self.half_b = Court.objects.create(
            venue=self.venue, sport=self.futsal, name="Half B", parent=self.full
        )
        self.pool = Court.objects.create(
            venue=self.venue, sport=self.futsal, name="Pool", is_bookable=False
        )

        self.player = User.objects.create_user(phone="9802400001", password=PW)
        self.owner = User.objects.create_user(phone="9861300001", password=PW)
        self.viewer = User.objects.create_user(phone="9861300002", password=PW)
        Membership.objects.create(user=self.owner, venue=self.venue, role=VenueRole.OWNER)
        # Staff role holds booking.view/create/cancel and slot.manage, not court.manage.
        Membership.objects.create(user=self.viewer, venue=self.venue, role=VenueRole.STAFF)

        self.day = (timezone.localtime(timezone.now()) + timedelta(days=2)).date()

    def client_for(self, user):
        # Mint the token directly. Going through /login would trip the 10/min
        # throttle, and the login flow is already covered in apps.accounts.
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return c


class PublicBrowsingTests(ApiBase):
    def test_venue_list_is_public(self):
        r = APIClient().get("/api/venues/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data[0]["slug"], "bhaktapur-futsal")
        self.assertEqual(r.data[0]["sports"], ["Futsal"])

    def test_venue_detail_lists_courts_and_hours(self):
        r = APIClient().get("/api/venues/bhaktapur-futsal/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data["courts"]), 4)
        self.assertEqual(len(r.data["hours"]), 7)

    def test_court_reports_what_it_shares_space_with(self):
        r = APIClient().get("/api/venues/bhaktapur-futsal/")
        half_a = next(c for c in r.data["courts"] if c["name"] == "Half A")
        self.assertEqual(half_a["shares_space_with"], [self.full.pk])

    def test_availability_excludes_non_bookable_courts(self):
        r = APIClient().get(
            f"/api/venues/bhaktapur-futsal/availability/?date={self.day.isoformat()}"
        )
        self.assertEqual(r.status_code, 200)
        names = [c["court"]["name"] for c in r.data["courts"]]
        self.assertNotIn("Pool", names)
        self.assertEqual(len(names), 3)

    def test_availability_rejects_a_bad_date(self):
        r = APIClient().get("/api/venues/bhaktapur-futsal/availability/?date=tomorrow")
        self.assertEqual(r.status_code, 400)

    def test_availability_reflects_the_court_tree(self):
        self.client_for(self.player).post(
            "/api/bookings/",
            {"court": self.full.pk, "start_at": at(self.day, 13), "end_at": at(self.day, 14)},
            format="json",
        )
        r = APIClient().get(
            f"/api/venues/bhaktapur-futsal/availability/?date={self.day.isoformat()}"
            f"&court={self.half_a.pk}"
        )
        slot = next(s for s in r.data["courts"][0]["slots"] if s["start_at"].startswith(
            f"{self.day.isoformat()}T13"
        ))
        self.assertFalse(slot["is_available"])
        self.assertEqual(slot["held_by"], "Full pitch")


class PlayerBookingTests(ApiBase):
    def book(self, client, court, h1, h2):
        return client.post(
            "/api/bookings/",
            {"court": court.pk, "start_at": at(self.day, h1), "end_at": at(self.day, h2)},
            format="json",
        )

    def test_player_books_and_sees_it(self):
        c = self.client_for(self.player)
        r = self.book(c, self.half_a, 13, 14)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["source"], "online")

        mine = c.get("/api/bookings/")
        self.assertEqual(len(mine.data), 1)

    def test_double_booking_through_the_tree_is_refused(self):
        c = self.client_for(self.player)
        self.book(c, self.full, 13, 14)
        clash = self.book(c, self.half_b, 13, 14)
        self.assertEqual(clash.status_code, 400)
        self.assertIn("Full pitch", str(clash.data))

    def test_booking_requires_auth(self):
        self.assertEqual(self.book(APIClient(), self.half_a, 13, 14).status_code, 401)

    def test_player_cannot_book_a_non_bookable_court(self):
        r = self.book(self.client_for(self.player), self.pool, 13, 14)
        self.assertEqual(r.status_code, 400)

    def test_player_cannot_set_a_guest_name(self):
        c = self.client_for(self.player)
        r = c.post(
            "/api/bookings/",
            {
                "court": self.half_a.pk,
                "start_at": at(self.day, 13),
                "end_at": at(self.day, 14),
                "guest_name": "Somebody Else",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        self.assertEqual(Booking.objects.get().guest_name, "")

    def test_cancel_frees_the_slot(self):
        c = self.client_for(self.player)
        booking_id = self.book(c, self.half_a, 13, 14).data["id"]
        r = c.post(f"/api/bookings/{booking_id}/cancel/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["status"], Status.CANCELLED)
        self.assertEqual(self.book(c, self.full, 13, 14).status_code, 201)

    def test_cannot_cancel_someone_elses_booking(self):
        booking_id = self.book(self.client_for(self.player), self.half_a, 13, 14).data["id"]
        other = User.objects.create_user(phone="9741500001", password=PW)
        r = self.client_for(other).post(f"/api/bookings/{booking_id}/cancel/")
        self.assertEqual(r.status_code, 404)

    def test_my_bookings_never_leak_other_players(self):
        self.book(self.client_for(self.player), self.half_a, 13, 14)
        other = User.objects.create_user(phone="9741500001", password=PW)
        self.assertEqual(len(self.client_for(other).get("/api/bookings/").data), 0)


class VenueAdminTests(ApiBase):
    def url(self, path):
        return f"/api/admin/venues/{self.venue.pk}/{path}"

    def test_staff_can_record_a_walk_in(self):
        r = self.client_for(self.viewer).post(
            self.url("bookings/"),
            {
                "court": self.half_a.pk,
                "start_at": at(self.day, 13),
                "end_at": at(self.day, 14),
                "guest_name": "Bibek Thapa",
                "guest_phone": "9741500001",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["source"], "counter")
        self.assertEqual(r.data["who"], "Bibek Thapa")
        # Recorded for the guest, not owned by the staff member who typed it.
        self.assertIsNone(Booking.objects.get().user_id)

    def test_walk_in_phone_is_normalized(self):
        self.client_for(self.viewer).post(
            self.url("bookings/"),
            {
                "court": self.half_a.pk,
                "start_at": at(self.day, 15),
                "end_at": at(self.day, 16),
                "guest_name": "Bibek Thapa",
                "guest_phone": "974 150 0001",
            },
            format="json",
        )
        self.assertEqual(Booking.objects.get().guest_phone, "+9779741500001")

    def test_outsider_cannot_touch_the_venue(self):
        c = self.client_for(self.player)
        self.assertEqual(c.get(self.url("bookings/")).status_code, 403)
        self.assertEqual(c.get(self.url("courts/")).status_code, 403)

    def test_staff_lacks_court_manage(self):
        c = self.client_for(self.viewer)
        self.assertEqual(c.get(self.url("courts/")).status_code, 403)
        self.assertEqual(
            c.post(
                self.url("courts/"),
                {"name": "Sneaky Court", "sport": self.futsal.pk},
                format="json",
            ).status_code,
            403,
        )

    def test_owner_manages_courts(self):
        c = self.client_for(self.owner)
        r = c.post(
            self.url("courts/"),
            {"name": "Badminton 1", "sport": self.futsal.pk, "format": "singles"},
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)

        # Delete retires rather than destroys, because bookings reference courts.
        self.assertEqual(c.delete(self.url(f"courts/{r.data['id']}/")).status_code, 204)
        self.assertFalse(Court.objects.get(pk=r.data["id"]).is_active)

    def test_court_cannot_be_parented_across_venues(self):
        other = Venue.objects.create(name="Prime Futsal")
        stray = Court.objects.create(venue=other, sport=self.futsal, name="Court 1")
        r = self.client_for(self.owner).post(
            self.url("courts/"),
            {"name": "Odd court", "sport": self.futsal.pk, "parent": stray.pk},
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_blocking_a_slot_removes_it_from_public_availability(self):
        r = self.client_for(self.viewer).post(
            self.url("blocks/"),
            {
                "court": self.full.pk,
                "start_at": at(self.day, 13),
                "end_at": at(self.day, 14),
                "reason": "Ground repairs",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)

        avail = APIClient().get(
            f"/api/venues/bhaktapur-futsal/availability/?date={self.day.isoformat()}"
            f"&court={self.half_a.pk}"
        )
        slot = next(
            s for s in avail.data["courts"][0]["slots"]
            if s["start_at"].startswith(f"{self.day.isoformat()}T13")
        )
        self.assertEqual(slot["reason"], "blocked")

        clash = self.client_for(self.player).post(
            "/api/bookings/",
            {"court": self.half_a.pk, "start_at": at(self.day, 13), "end_at": at(self.day, 14)},
            format="json",
        )
        self.assertEqual(clash.status_code, 400)

    def test_bookings_from_another_venue_are_not_listed(self):
        other = Venue.objects.create(name="Prime Futsal")
        for wd in range(7):
            OpeningHours.objects.create(
                venue=other, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        other_court = Court.objects.create(venue=other, sport=self.futsal, name="Court 1")
        Booking.objects.create(
            court=other_court, start_at=at(self.day, 13), end_at=at(self.day, 14)
        )
        r = self.client_for(self.owner).get(self.url("bookings/"))
        self.assertEqual(len(r.data), 0)

    def test_cannot_create_a_booking_on_another_venues_court(self):
        other = Venue.objects.create(name="Prime Futsal")
        other_court = Court.objects.create(venue=other, sport=self.futsal, name="Court 1")
        r = self.client_for(self.owner).post(
            self.url("bookings/"),
            {"court": other_court.pk, "start_at": at(self.day, 13), "end_at": at(self.day, 14)},
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_platform_admin_reaches_every_venue(self):
        boss = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )
        self.assertEqual(self.client_for(boss).get(self.url("bookings/")).status_code, 200)


class PlatformOverviewTests(ApiBase):
    def test_counts_are_per_venue(self):
        boss = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )
        Booking.objects.create(
            court=self.half_a, start_at=at(self.day, 13), end_at=at(self.day, 14)
        )
        r = self.client_for(boss).get("/api/platform/venues/")
        self.assertEqual(r.status_code, 200)

        row = next(v for v in r.data if v["slug"] == "bhaktapur-futsal")
        self.assertEqual(row["court_count"], 4)
        self.assertEqual(row["staff_count"], 2)
        self.assertEqual(row["upcoming_bookings"], 1)

    def test_venue_staff_cannot_see_the_platform_view(self):
        self.assertEqual(
            self.client_for(self.owner).get("/api/platform/venues/").status_code, 403
        )

    def test_players_cannot_see_the_platform_view(self):
        self.assertEqual(
            self.client_for(self.player).get("/api/platform/venues/").status_code, 403
        )

    def test_inactive_venues_are_included(self):
        boss = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )
        Venue.objects.create(name="Closed Down Futsal", is_active=False)
        r = self.client_for(boss).get("/api/platform/venues/")
        self.assertIn("Closed Down Futsal", [v["name"] for v in r.data])
        # ...but the public list still hides them.
        pub = APIClient().get("/api/venues/")
        self.assertNotIn("Closed Down Futsal", [v["name"] for v in pub.data])
