from datetime import datetime, time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Membership, PlatformRole, User, VenueRole
from apps.accounts.serializers import issue_tokens
from apps.bookings.models import Booking, Status
from apps.bookings.services import create_booking
from apps.pricing.models import PriceRule
from apps.pricing.payments import Payment
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .models import AuditEvent

PW = "correct-horse-9"


def at(d, hour):
    return timezone.make_aware(
        datetime.combine(d, time(hour)), timezone.get_current_timezone()
    )


class CatalogueBase(TestCase):
    def setUp(self):
        self.sport = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(name="Bhaktapur Futsal", city="Bhaktapur")
        self.other = Venue.objects.create(name="Prime Futsal", city="Lalitpur")
        for v in (self.venue, self.other):
            for wd in range(7):
                OpeningHours.objects.create(
                    venue=v, weekday=wd, opens_at=time(6), closes_at=time(22)
                )
        self.court = Court.objects.create(venue=self.venue, sport=self.sport, name="Full Pitch")
        self.other_court = Court.objects.create(
            venue=self.other, sport=self.sport, name="Main Pitch"
        )
        PriceRule.objects.create(venue=self.venue, name="Flat", amount=Decimal("1000"))
        PriceRule.objects.create(venue=self.other, name="Flat", amount=Decimal("1000"))

        self.admin = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )
        self.owner = User.objects.create_user(phone="9861300001", password=PW)
        self.player = User.objects.create_user(phone="9802400001", password=PW)
        Membership.objects.create(user=self.owner, venue=self.venue, role=VenueRole.OWNER)

        self.day = (timezone.localtime(timezone.now()) + timedelta(days=2)).date()

    def client_for(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return c


class CrossVenueTests(CatalogueBase):
    def test_courts_list_spans_venues_and_filters(self):
        c = self.client_for(self.admin)
        self.assertEqual(len(c.get("/api/platform/courts/").data), 2)
        filtered = c.get(f"/api/platform/courts/?venue={self.venue.pk}")
        self.assertEqual([x["name"] for x in filtered.data], ["Full Pitch"])

    def test_admin_creates_a_court_at_any_venue(self):
        r = self.client_for(self.admin).post(
            "/api/platform/courts/",
            {"venue": self.other.pk, "name": "Court 2", "sport": self.sport.pk},
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Court.objects.get(name="Court 2").venue, self.other)
        self.assertTrue(AuditEvent.objects.filter(action="court.create").exists())

    def test_deleting_a_court_retires_it(self):
        self.client_for(self.admin).delete(f"/api/platform/courts/{self.court.pk}/")
        self.court.refresh_from_db()
        self.assertFalse(self.court.is_active)

    def test_opening_hours_are_editable(self):
        """The whole point of this screen: nothing else can edit these now."""
        row = OpeningHours.objects.filter(venue=self.venue, weekday=0).first()
        r = self.client_for(self.admin).patch(
            f"/api/platform/hours/{row.pk}/", {"opens_at": "07:30"}, format="json"
        )
        self.assertEqual(r.status_code, 200, r.data)
        row.refresh_from_db()
        self.assertEqual(row.opens_at, time(7, 30))

    def test_opening_hours_reject_a_backwards_window(self):
        row = OpeningHours.objects.filter(venue=self.venue, weekday=0).first()
        r = self.client_for(self.admin).patch(
            f"/api/platform/hours/{row.pk}/", {"closes_at": "05:00"}, format="json"
        )
        self.assertEqual(r.status_code, 400)

    def test_sport_in_use_cannot_be_deleted(self):
        r = self.client_for(self.admin).delete(f"/api/platform/sports/{self.sport.pk}/")
        self.assertEqual(r.status_code, 400)
        self.assertTrue(Sport.objects.filter(pk=self.sport.pk).exists())

    def test_price_rules_and_holidays_are_manageable_across_venues(self):
        c = self.client_for(self.admin)
        rule = c.post(
            "/api/platform/price-rules/",
            {"venue": self.other.pk, "kind": "base", "applies_on": "always", "amount": "1500"},
            format="json",
        )
        self.assertEqual(rule.status_code, 201, rule.data)

        holiday = c.post(
            "/api/platform/holidays/",
            {"venue": self.other.pk, "date": str(self.day), "name": "Dashain"},
            format="json",
        )
        self.assertEqual(holiday.status_code, 201, holiday.data)

    def test_venue_owner_is_locked_out_of_all_of_it(self):
        c = self.client_for(self.owner)
        for path in ("courts", "hours", "sports", "bookings", "payments", "price-rules"):
            self.assertEqual(
                c.get(f"/api/platform/{path}/").status_code, 403, path
            )


class PlatformBookingTests(CatalogueBase):
    def setUp(self):
        super().setUp()
        self.booking = create_booking(
            self.court, at(self.day, 13), at(self.day, 14), user=self.player
        )
        self.elsewhere = create_booking(
            self.other_court, at(self.day, 13), at(self.day, 14), user=self.player
        )

    def test_list_spans_venues(self):
        r = self.client_for(self.admin).get("/api/platform/bookings/")
        self.assertEqual(len(r.data), 2)

    def test_search_by_the_person(self):
        r = self.client_for(self.admin).get("/api/platform/bookings/?q=9802400001")
        self.assertEqual(len(r.data), 2)

    def test_cancel_is_audited(self):
        r = self.client_for(self.admin).post(
            f"/api/platform/bookings/{self.booking.pk}/cancel/"
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Booking.objects.get(pk=self.booking.pk).status, Status.CANCELLED)
        self.assertTrue(AuditEvent.objects.filter(action="booking.cancel").exists())

    def test_bulk_cancel(self):
        r = self.client_for(self.admin).post(
            "/api/platform/bookings/bulk-cancel/",
            {"ids": [self.booking.pk, self.elsewhere.pk], "reason": "Rained off"},
            format="json",
        )
        self.assertEqual(r.data["cancelled"], 2)
        self.assertEqual(Booking.objects.filter(status=Status.CANCELLED).count(), 2)

        # One row for the batch, not one per booking.
        event = AuditEvent.objects.get(action="booking.bulk_cancel")
        self.assertIn("Rained off", event.summary)

    def test_bulk_cancel_needs_ids(self):
        r = self.client_for(self.admin).post(
            "/api/platform/bookings/bulk-cancel/", {"ids": []}, format="json"
        )
        self.assertEqual(r.status_code, 400)

    def test_bulk_cancel_skips_already_cancelled(self):
        self.booking.cancel()
        r = self.client_for(self.admin).post(
            "/api/platform/bookings/bulk-cancel/",
            {"ids": [self.booking.pk, self.elsewhere.pk]},
            format="json",
        )
        self.assertEqual(r.data["cancelled"], 1)


class RefundTests(CatalogueBase):
    def setUp(self):
        super().setUp()
        self.booking = create_booking(
            self.court, at(self.day, 13), at(self.day, 14), user=self.player
        )
        Payment.objects.create(booking=self.booking, amount=Decimal("1000"))

    def refund(self, amount):
        return self.client_for(self.admin).post(
            "/api/platform/payments/",
            {"booking": self.booking.pk, "amount": str(amount), "note": "Venue at fault"},
            format="json",
        )

    def test_refund_is_a_negative_payment(self):
        r = self.refund("-400")
        self.assertEqual(r.status_code, 201, r.data)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.amount_paid, Decimal("600.00"))
        self.assertEqual(self.booking.payment_status, "partial")

    def test_full_refund_returns_the_booking_to_unpaid(self):
        self.refund("-1000")
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.amount_paid, Decimal("0.00"))
        self.assertEqual(self.booking.payment_status, "unpaid")

    def test_cannot_refund_more_than_was_taken(self):
        r = self.refund("-1500")
        self.assertEqual(r.status_code, 400)
        self.assertIn("cannot be refunded by more", str(r.data))

    def test_zero_is_rejected(self):
        self.assertEqual(self.refund("0").status_code, 400)

    def test_refund_is_audited_as_a_refund(self):
        self.refund("-400")
        event = AuditEvent.objects.get(action="payment.refund")
        self.assertIn("Refunded Rs. 400", event.summary)

    def test_venue_staff_cannot_refund_through_their_own_endpoint(self):
        """Refunds are a platform action. The counter records takings only."""
        r = self.client_for(self.owner).post(
            f"/api/admin/venues/{self.venue.pk}/payments/",
            {"booking": self.booking.pk, "amount": "-400"},
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_summary_separates_taken_from_refunded(self):
        self.refund("-400")
        r = self.client_for(self.admin).get("/api/platform/payments/summary/")
        self.assertEqual(Decimal(r.data["taken"]), Decimal("1000.00"))
        self.assertEqual(Decimal(r.data["refunded"]), Decimal("400.00"))
        self.assertEqual(Decimal(r.data["net"]), Decimal("600.00"))

    def test_refunds_filter(self):
        self.refund("-400")
        r = self.client_for(self.admin).get("/api/platform/payments/?refunds=true")
        self.assertEqual(len(r.data), 1)
        self.assertTrue(r.data[0]["is_refund"])


class SearchTests(CatalogueBase):
    def setUp(self):
        super().setUp()
        create_booking(self.court, at(self.day, 13), at(self.day, 14), user=self.player)

    def test_finds_across_types(self):
        r = self.client_for(self.admin).get("/api/platform/search/?q=Bhaktapur")
        labels = [g["label"] for g in r.data["groups"]]
        self.assertIn("Venues", labels)

    def test_finds_a_person_by_phone(self):
        r = self.client_for(self.admin).get("/api/platform/search/?q=9802400001")
        groups = {g["label"]: g["results"] for g in r.data["groups"]}
        self.assertIn("People", groups)
        self.assertIn("Bookings", groups)

    def test_short_query_returns_nothing(self):
        r = self.client_for(self.admin).get("/api/platform/search/?q=a")
        self.assertEqual(r.data["groups"], [])

    def test_search_is_platform_only(self):
        self.assertEqual(
            self.client_for(self.owner).get("/api/platform/search/?q=Bhaktapur").status_code,
            403,
        )


class BulkUserTests(CatalogueBase):
    def test_bulk_deactivate(self):
        r = self.client_for(self.admin).post(
            "/api/platform/users-bulk/",
            {"ids": [self.player.pk, self.owner.pk]},
            format="json",
        )
        self.assertEqual(r.data["updated"], 2)
        self.player.refresh_from_db()
        self.assertFalse(self.player.is_active)

    def test_an_operator_cannot_deactivate_themselves(self):
        r = self.client_for(self.admin).post(
            "/api/platform/users-bulk/",
            {"ids": [self.admin.pk, self.player.pk]},
            format="json",
        )
        self.assertEqual(r.data["updated"], 1)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_other_platform_admins_are_protected_from_bulk_deactivation(self):
        peer = User.objects.create_user(
            phone="9801000009", password=PW, platform_role=PlatformRole.ADMIN
        )
        self.client_for(self.admin).post(
            "/api/platform/users-bulk/", {"ids": [peer.pk]}, format="json"
        )
        peer.refresh_from_db()
        self.assertTrue(peer.is_active)

    def test_bulk_restore(self):
        self.player.is_active = False
        self.player.save()
        self.client_for(self.admin).post(
            "/api/platform/users-bulk/",
            {"ids": [self.player.pk], "activate": True},
            format="json",
        )
        self.player.refresh_from_db()
        self.assertTrue(self.player.is_active)
