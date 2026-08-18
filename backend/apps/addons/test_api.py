from datetime import datetime, time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Membership, PlatformRole, User, VenueRole
from apps.accounts.serializers import issue_tokens
from apps.pricing.models import PriceRule
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .models import AddOn

PW = "correct-horse-9"


class ApiBase(TestCase):
    def setUp(self):
        self.futsal = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(
            name="Dhanyentari Futsal", notifications_enabled=False
        )
        for wd in range(7):
            OpeningHours.objects.create(
                venue=self.venue, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        self.court = Court.objects.create(
            venue=self.venue, sport=self.futsal, name="Pitch A"
        )
        PriceRule.objects.create(venue=self.venue, kind="base", amount=Decimal("1500"))

        self.owner = User.objects.create_user(phone="9841100001", password=PW)
        self.staff = User.objects.create_user(phone="9861300002", password=PW)
        self.player = User.objects.create_user(phone="9802400001", password=PW)
        self.outsider = User.objects.create_user(phone="9741500001", password=PW)
        Membership.objects.create(user=self.owner, venue=self.venue, role=VenueRole.OWNER)
        Membership.objects.create(user=self.staff, venue=self.venue, role=VenueRole.STAFF)

        self.bibs = AddOn.objects.create(
            venue=self.venue, name="Bibs", price=Decimal("200"), unit="per set"
        )
        self.water = AddOn.objects.create(
            venue=self.venue, name="Water", price=Decimal("50"), max_per_booking=30
        )

    def client_for(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return c

    def admin_url(self, path):
        return f"/api/admin/venues/{self.venue.pk}/{path}"

    def slot(self, days=3):
        tz = timezone.get_current_timezone()
        day = (timezone.localtime(timezone.now()) + timedelta(days=days)).date()
        start = timezone.make_aware(datetime.combine(day, time(19)), tz)
        return start, start + timedelta(hours=1)

    def make_booking(self, addons=None, days=3):
        start, end = self.slot(days)
        body = {"court": self.court.pk, "start_at": start.isoformat(), "end_at": end.isoformat()}
        if addons is not None:
            body["addons"] = addons
        return self.client_for(self.player).post("/api/bookings/", body, format="json")


class PublicCatalogueTests(ApiBase):
    def test_the_catalogue_rides_along_with_the_venue(self):
        r = APIClient().get(f"/api/venues/{self.venue.slug}/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual({a["name"] for a in r.data["addons"]}, {"Bibs", "Water"})

    def test_a_court_lists_what_it_can_offer(self):
        r = APIClient().get(f"/api/courts/{self.court.pk}/addons/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data), 2)

    def test_a_basket_can_be_priced_without_signing_in(self):
        r = APIClient().post(
            "/api/addon-quote/",
            {"court": self.court.pk, "addons": [{"addon": self.bibs.pk, "quantity": 2}]},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["total"], Decimal("400.00"))

    def test_retired_items_are_hidden(self):
        self.water.is_active = False
        self.water.save()
        r = APIClient().get(f"/api/courts/{self.court.pk}/addons/")
        self.assertEqual({a["name"] for a in r.data}, {"Bibs"})


class BookingWithAddOnsTests(ApiBase):
    def test_extras_can_be_ordered_with_the_booking(self):
        r = self.make_booking([{"addon": self.bibs.pk, "quantity": 1}, {"addon": self.water.pk, "quantity": 4}])
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["addons_total"], "400.00")
        self.assertEqual(r.data["total_due"], "1900.00")
        self.assertEqual(len(r.data["addons"]), 2)

    def test_a_booking_without_extras_is_unchanged(self):
        r = self.make_booking()
        self.assertEqual(r.data["addons_total"], "0.00")
        self.assertEqual(r.data["total_due"], "1500.00")

    def test_a_bad_basket_does_not_leave_a_booking_behind(self):
        from apps.bookings.models import Booking

        r = self.make_booking([{"addon": self.bibs.pk, "quantity": 999}])
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Booking.objects.count(), 0)

    def test_another_venues_item_is_refused(self):
        other = Venue.objects.create(name="Prime Futsal")
        stray = AddOn.objects.create(venue=other, name="Towel", price=Decimal("100"))
        r = self.make_booking([{"addon": stray.pk, "quantity": 1}])
        self.assertEqual(r.status_code, 400)

    def test_a_player_can_change_their_order_before_kick_off(self):
        booking = self.make_booking([{"addon": self.bibs.pk, "quantity": 1}]).data
        r = self.client_for(self.player).post(
            f"/api/bookings/{booking['id']}/addons/",
            {"addons": [{"addon": self.water.pk, "quantity": 2}]},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["addons_total"], "100.00")

    def test_a_player_cannot_touch_somebody_elses_order(self):
        booking = self.make_booking().data
        r = self.client_for(self.outsider).post(
            f"/api/bookings/{booking['id']}/addons/",
            {"addons": [{"addon": self.water.pk, "quantity": 1}]},
            format="json",
        )
        self.assertEqual(r.status_code, 404)

    def test_extras_do_not_change_the_commission(self):
        from apps.billing.models import CommissionEntry

        booking = self.make_booking([{"addon": self.bibs.pk, "quantity": 5}]).data
        entry = CommissionEntry.objects.get(booking_id=booking["id"])
        self.assertEqual(entry.basis_amount, Decimal("1500.00"))


class VenueCatalogueTests(ApiBase):
    def test_an_owner_manages_the_catalogue(self):
        r = self.client_for(self.owner).post(
            self.admin_url("addons/"),
            {"name": "Boots", "price": "300", "unit": "per pair", "sport": self.futsal.pk},
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["label"], "Boots (per pair)")

    def test_counter_staff_do_not_set_prices(self):
        # An add-on price is a price, so it sits with pricing.manage.
        r = self.client_for(self.staff).get(self.admin_url("addons/"))
        self.assertEqual(r.status_code, 403)

    def test_an_outsider_gets_nothing(self):
        r = self.client_for(self.outsider).get(self.admin_url("addons/"))
        self.assertEqual(r.status_code, 403)

    def test_a_venue_cannot_plant_an_item_on_another_venue(self):
        other = Venue.objects.create(name="Prime Futsal")
        r = self.client_for(self.owner).post(
            self.admin_url("addons/"),
            {"name": "Towel", "price": "100", "venue": other.pk},
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["venue"], self.venue.pk)

    def test_a_sold_item_is_retired_rather_than_deleted(self):
        self.make_booking([{"addon": self.bibs.pk, "quantity": 1}])
        r = self.client_for(self.owner).delete(self.admin_url(f"addons/{self.bibs.pk}/"))
        self.assertEqual(r.status_code, 204)

        self.bibs.refresh_from_db()
        self.assertFalse(self.bibs.is_active)

    def test_an_unsold_item_is_deleted_outright(self):
        r = self.client_for(self.owner).delete(self.admin_url(f"addons/{self.water.pk}/"))
        self.assertEqual(r.status_code, 204)
        self.assertFalse(AddOn.objects.filter(pk=self.water.pk).exists())


class CounterOrderTests(ApiBase):
    def test_staff_can_add_extras_at_the_counter(self):
        booking = self.make_booking().data
        r = self.client_for(self.staff).post(
            self.admin_url(f"bookings/{booking['id']}/addons/"),
            {"addons": [{"addon": self.water.pk, "quantity": 3}]},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["addons_total"], "150.00")

    def test_staff_cannot_reach_another_venues_booking(self):
        other = Venue.objects.create(name="Prime Futsal")
        r = self.client_for(self.staff).post(
            f"/api/admin/venues/{other.pk}/bookings/1/addons/",
            {"addons": []},
            format="json",
        )
        self.assertEqual(r.status_code, 403)


class TakingsTests(ApiBase):
    def test_cash_up_separates_court_time_from_extras(self):
        start, _ = self.slot(days=1)
        self.make_booking([{"addon": self.bibs.pk, "quantity": 2}], days=1)

        r = self.client_for(self.owner).get(
            self.admin_url(f"takings/?date={timezone.localtime(start).date()}")
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["court_value"], Decimal("1500.00"))
        self.assertEqual(r.data["addons_value"], Decimal("400.00"))
        self.assertEqual(r.data["expected"], Decimal("1900.00"))

    def test_the_outstanding_list_shows_the_whole_bill(self):
        start, _ = self.slot(days=1)
        self.make_booking([{"addon": self.bibs.pk, "quantity": 1}], days=1)

        r = self.client_for(self.owner).get(
            self.admin_url(f"takings/?date={timezone.localtime(start).date()}")
        )
        row = r.data["outstanding"][0]
        self.assertEqual(row["addons_total"], Decimal("200.00"))
        self.assertEqual(row["total_due"], Decimal("1700.00"))
        self.assertEqual(row["balance"], Decimal("1700.00"))


class PlatformTests(ApiBase):
    def setUp(self):
        super().setUp()
        self.boss = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )

    def test_an_operator_sees_every_venues_catalogue(self):
        other = Venue.objects.create(name="Prime Futsal")
        AddOn.objects.create(venue=other, name="Towel", price=Decimal("100"))

        r = self.client_for(self.boss).get("/api/platform/addons/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data), 3)

    def test_an_operator_can_fix_a_mispriced_item(self):
        r = self.client_for(self.boss).patch(
            f"/api/platform/addons/{self.bibs.pk}/", {"price": "250"}, format="json"
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.bibs.refresh_from_db()
        self.assertEqual(self.bibs.price, Decimal("250.00"))

    def test_that_edit_is_audited(self):
        from apps.platformops.models import AuditEvent

        self.client_for(self.boss).patch(
            f"/api/platform/addons/{self.bibs.pk}/", {"price": "250"}, format="json"
        )
        self.assertTrue(AuditEvent.objects.filter(action="addon.update").exists())

    def test_sales_are_reported_per_venue(self):
        self.make_booking([{"addon": self.bibs.pk, "quantity": 2}])
        r = self.client_for(self.boss).get("/api/platform/addons/sales/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data[0]["value"], Decimal("400.00"))
        self.assertEqual(r.data[0]["units"], 2)

    def test_a_player_cannot_reach_the_platform_catalogue(self):
        r = self.client_for(self.player).get("/api/platform/addons/")
        self.assertEqual(r.status_code, 403)
