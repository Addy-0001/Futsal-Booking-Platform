from datetime import datetime, time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Membership, User, VenueRole
from apps.accounts.serializers import issue_tokens
from apps.bookings.services import create_booking
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .models import PriceRule
from .payments import Payment

PW = "correct-horse-9"


def at(d, hour):
    return timezone.make_aware(
        datetime.combine(d, time(hour)), timezone.get_current_timezone()
    )


class ApiBase(TestCase):
    def setUp(self):
        self.sport = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(name="Bhaktapur Futsal")
        for wd in range(7):
            OpeningHours.objects.create(
                venue=self.venue, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        self.court = Court.objects.create(venue=self.venue, sport=self.sport, name="Full Pitch")
        PriceRule.objects.create(
            venue=self.venue,
            name="Evening",
            amount=Decimal("1500"),
            starts_at=time(17),
            ends_at=time(22),
        )

        self.owner = User.objects.create_user(phone="9861300001", password=PW)
        self.staff = User.objects.create_user(phone="9861300002", password=PW)
        self.player = User.objects.create_user(phone="9802400001", password=PW)
        Membership.objects.create(user=self.owner, venue=self.venue, role=VenueRole.OWNER)
        Membership.objects.create(user=self.staff, venue=self.venue, role=VenueRole.STAFF)

        self.day = (timezone.localtime(timezone.now()) + timedelta(days=2)).date()

    def client_for(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return c

    def url(self, path):
        return f"/api/admin/venues/{self.venue.pk}/{path}"


class QuoteApiTests(ApiBase):
    def test_quote_is_public_so_prices_show_before_sign_in(self):
        r = APIClient().post(
            "/api/quote/",
            {"court": self.court.pk, "start_at": at(self.day, 19), "end_at": at(self.day, 20)},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(Decimal(r.data["amount"]), Decimal("1500.00"))

    def test_availability_carries_a_price_per_slot(self):
        r = APIClient().get(
            f"/api/venues/{self.venue.slug}/availability/?date={self.day.isoformat()}"
        )
        slots = r.data["courts"][0]["slots"]
        evening = next(s for s in slots if s["start_at"].startswith(f"{self.day}T19"))
        midday = next(s for s in slots if s["start_at"].startswith(f"{self.day}T13"))
        self.assertEqual(Decimal(evening["price"]), Decimal("1500.00"))
        # No daytime rule was set, so the slot is unpriced rather than free.
        self.assertIsNone(midday["price"])


class PriceRuleApiTests(ApiBase):
    def test_owner_manages_rules(self):
        r = self.client_for(self.owner).post(
            self.url("price-rules/"),
            {
                "name": "Morning",
                "kind": "base",
                "applies_on": "always",
                "amount": "1200",
                "starts_at": "06:00",
                "ends_at": "11:00",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertIn("Rs. 1,200 an hour", r.data["summary"])

    def test_staff_cannot_change_prices(self):
        c = self.client_for(self.staff)
        self.assertEqual(c.get(self.url("price-rules/")).status_code, 403)
        self.assertEqual(
            c.post(
                self.url("price-rules/"),
                {"kind": "base", "amount": "1", "applies_on": "always"},
                format="json",
            ).status_code,
            403,
        )

    def test_owner_creates_a_fixed_price_rule(self):
        c = self.client_for(self.owner)
        r = c.post(
            self.url("price-rules/"),
            {
                "name": "Dashain flat rate",
                "kind": "override",
                "applies_on": "holiday",
                "amount": "2500",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertIn("flat, ignoring surcharges", r.data["summary"])

    def test_fixed_price_beats_a_surcharge_end_to_end(self):
        c = self.client_for(self.owner)
        c.post(
            self.url("holidays/"), {"date": str(self.day), "name": "Dashain"}, format="json"
        )
        c.post(
            self.url("price-rules/"),
            {"kind": "surcharge", "applies_on": "holiday", "multiplier": "2"},
            format="json",
        )

        # With only the surcharge: 1500 evening doubled.
        quoted = APIClient().post(
            "/api/quote/",
            {"court": self.court.pk, "start_at": at(self.day, 19), "end_at": at(self.day, 20)},
            format="json",
        )
        self.assertEqual(Decimal(quoted.data["amount"]), Decimal("3000.00"))

        c.post(
            self.url("price-rules/"),
            {"kind": "override", "applies_on": "holiday", "amount": "2500"},
            format="json",
        )

        # The fixed price replaces the bracket and skips the surcharge entirely.
        quoted = APIClient().post(
            "/api/quote/",
            {"court": self.court.pk, "start_at": at(self.day, 19), "end_at": at(self.day, 20)},
            format="json",
        )
        self.assertEqual(Decimal(quoted.data["amount"]), Decimal("2500.00"))
        self.assertTrue(quoted.data["breakdown"]["fixed_price"])

    def test_fixed_price_without_an_amount_is_rejected(self):
        r = self.client_for(self.owner).post(
            self.url("price-rules/"),
            {"kind": "override", "applies_on": "holiday"},
            format="json",
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("amount", r.data)

    def test_invalid_rule_is_rejected_with_a_field_error(self):
        r = self.client_for(self.owner).post(
            self.url("price-rules/"),
            {"kind": "surcharge", "applies_on": "holiday"},
            format="json",
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("multiplier", r.data)

    def test_owner_manages_holidays(self):
        r = self.client_for(self.owner).post(
            self.url("holidays/"), {"date": str(self.day), "name": "Dashain"}, format="json"
        )
        self.assertEqual(r.status_code, 201, r.data)

    def test_players_cannot_reach_pricing(self):
        self.assertEqual(
            self.client_for(self.player).get(self.url("price-rules/")).status_code, 403
        )


class PaymentApiTests(ApiBase):
    def setUp(self):
        super().setUp()
        self.booking = create_booking(
            self.court, at(self.day, 19), at(self.day, 20), user=self.player
        )

    def test_staff_can_record_a_payment(self):
        r = self.client_for(self.staff).post(
            self.url("payments/"),
            {"booking": self.booking.pk, "amount": "1500", "method": "cash"},
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.payment_status, "paid")

    def test_payment_records_who_took_it(self):
        self.client_for(self.staff).post(
            self.url("payments/"),
            {"booking": self.booking.pk, "amount": "500"},
            format="json",
        )
        self.assertEqual(Payment.objects.get().recorded_by, self.staff)

    def test_players_cannot_record_payments(self):
        r = self.client_for(self.player).post(
            self.url("payments/"),
            {"booking": self.booking.pk, "amount": "1500"},
            format="json",
        )
        self.assertEqual(r.status_code, 403)

    def test_cannot_record_against_another_venues_booking(self):
        other = Venue.objects.create(name="Prime Futsal")
        for wd in range(7):
            OpeningHours.objects.create(
                venue=other, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        other_court = Court.objects.create(venue=other, sport=self.sport, name="Court 1")
        stray = create_booking(other_court, at(self.day, 19), at(self.day, 20), user=self.player)

        r = self.client_for(self.staff).post(
            self.url("payments/"), {"booking": stray.pk, "amount": "100"}, format="json"
        )
        self.assertEqual(r.status_code, 400)

    def test_zero_payment_is_rejected(self):
        r = self.client_for(self.staff).post(
            self.url("payments/"), {"booking": self.booking.pk, "amount": "0"}, format="json"
        )
        self.assertEqual(r.status_code, 400)

    def test_booking_payload_carries_payment_state(self):
        self.client_for(self.staff).post(
            self.url("payments/"),
            {"booking": self.booking.pk, "amount": "500"},
            format="json",
        )
        r = self.client_for(self.owner).get(self.url(f"bookings/?date={self.day}"))
        row = r.data[0]
        self.assertEqual(row["payment_status"], "partial")
        self.assertEqual(Decimal(row["balance"]), Decimal("1000.00"))
        self.assertEqual(len(row["payments"]), 1)


class TakingsApiTests(ApiBase):
    def test_cash_up_splits_by_method_and_lists_what_is_owed(self):
        paid = create_booking(self.court, at(self.day, 19), at(self.day, 20), user=self.player)
        Payment.objects.create(booking=paid, amount=Decimal("1000"), method="cash")
        Payment.objects.create(booking=paid, amount=Decimal("500"), method="esewa")

        owing = create_booking(self.court, at(self.day, 20), at(self.day, 21), user=self.player)

        r = self.client_for(self.staff).get(self.url(f"takings/?date={self.day}"))
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(Decimal(r.data["expected"]), Decimal("3000.00"))
        self.assertEqual(Decimal(r.data["collected"]), Decimal("1500.00"))
        self.assertEqual(Decimal(r.data["by_method"]["cash"]), Decimal("1000.00"))
        self.assertEqual(Decimal(r.data["by_method"]["esewa"]), Decimal("500.00"))

        self.assertEqual([o["id"] for o in r.data["outstanding"]], [owing.pk])
        self.assertEqual(Decimal(r.data["outstanding_total"]), Decimal("1500.00"))

    def test_advance_taken_earlier_still_counts_against_the_game_day(self):
        """An advance paid weeks ahead belongs to the day the game is played."""
        booking = create_booking(
            self.court, at(self.day, 19), at(self.day, 20), user=self.player
        )
        Payment.objects.create(booking=booking, amount=Decimal("500"), is_advance=True)

        r = self.client_for(self.staff).get(self.url(f"takings/?date={self.day}"))
        self.assertEqual(Decimal(r.data["collected"]), Decimal("500.00"))
        self.assertEqual(Decimal(r.data["outstanding_total"]), Decimal("1000.00"))

    def test_taken_today_tracks_the_cash_drawer_separately(self):
        """Money through the counter today, whichever game it was for."""
        booking = create_booking(
            self.court, at(self.day, 19), at(self.day, 20), user=self.player
        )
        Payment.objects.create(booking=booking, amount=Decimal("500"))

        today = timezone.localtime(timezone.now()).date()
        r = self.client_for(self.staff).get(self.url(f"takings/?date={today}"))
        self.assertEqual(Decimal(r.data["taken_today"]), Decimal("500.00"))
        # ...but no games are scheduled today, so nothing is expected.
        self.assertEqual(Decimal(r.data["expected"]), Decimal("0.00"))

    def test_players_cannot_see_takings(self):
        self.assertEqual(
            self.client_for(self.player).get(self.url(f"takings/?date={self.day}")).status_code,
            403,
        )
