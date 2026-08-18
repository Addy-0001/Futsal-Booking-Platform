from datetime import datetime, time, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Membership, User, VenueRole
from apps.accounts.serializers import issue_tokens
from apps.addons.models import AddOn
from apps.addons.services import set_order
from apps.bookings.services import create_booking
from apps.pricing.models import PriceRule
from apps.pricing.payments import Method, Payment
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .splits import even_split, preview, record_split

PW = "correct-horse-9"


class SplitBase(TestCase):
    def setUp(self):
        self.sport = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(
            name="Bhaktapur Futsal", notifications_enabled=False
        )
        for wd in range(7):
            OpeningHours.objects.create(
                venue=self.venue, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        self.court = Court.objects.create(venue=self.venue, sport=self.sport, name="Pitch A")
        PriceRule.objects.create(venue=self.venue, kind="base", amount=Decimal("1500"))

        self.player = User.objects.create_user(phone="9802400001", password=PW)
        self.staff = User.objects.create_user(phone="9861300002", password=PW)
        self.outsider = User.objects.create_user(phone="9741500001", password=PW)
        Membership.objects.create(user=self.staff, venue=self.venue, role=VenueRole.STAFF)

        self.booking = self.book()

    def book(self):
        tz = timezone.get_current_timezone()
        day = (timezone.localtime(timezone.now()) + timedelta(days=2)).date()
        start = timezone.make_aware(datetime.combine(day, time(19)), tz)
        return create_booking(
            self.court, start, start + timedelta(hours=1), user=self.player
        )

    def client_for(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return c

    def url(self, booking=None):
        b = booking or self.booking
        return f"/api/admin/venues/{self.venue.pk}/bookings/{b.pk}/split/"


class ArithmeticTests(SplitBase):
    def test_an_even_total_splits_evenly(self):
        self.assertEqual(even_split(Decimal("1500"), 3), [Decimal("500")] * 3)

    def test_the_parts_always_add_back_to_the_total(self):
        for total in ("1500", "1000", "1234", "999", "2350"):
            for ways in range(2, 12):
                parts = even_split(Decimal(total), ways)
                self.assertEqual(sum(parts), Decimal(total), f"{total}/{ways}")

    def test_the_odd_rupees_land_on_the_first_payer(self):
        # 1500 over 7 is 214.28...; six pay 214 and one pays 216.
        parts = even_split(Decimal("1500"), 7)
        self.assertEqual(parts[0], Decimal("216"))
        self.assertEqual(parts[1:], [Decimal("214")] * 6)

    def test_nothing_is_lost_to_rounding(self):
        parts = even_split(Decimal("1000"), 3)
        self.assertEqual(sum(parts), Decimal("1000"))
        self.assertEqual(parts, [Decimal("334"), Decimal("333"), Decimal("333")])

    def test_splitting_one_way_is_refused(self):
        with self.assertRaises(ValidationError):
            even_split(Decimal("1000"), 1)

    def test_an_absurd_number_of_ways_is_refused(self):
        with self.assertRaises(ValidationError):
            even_split(Decimal("1000"), 500)

    def test_splitting_nothing_is_refused(self):
        with self.assertRaises(ValidationError):
            even_split(Decimal("0"), 4)


class PreviewTests(SplitBase):
    def test_a_preview_records_nothing(self):
        preview(self.booking, 4)
        self.assertEqual(Payment.objects.count(), 0)

    def test_a_preview_splits_what_is_still_owed(self):
        Payment.objects.create(
            booking=self.booking, amount=Decimal("500"), method=Method.CASH
        )
        self.booking.refresh_from_db()

        result = preview(self.booking, 2)
        self.assertEqual(result["outstanding"], Decimal("1000.00"))
        self.assertEqual(result["parts"], [Decimal("500")] * 2)

    def test_extras_are_in_the_total_to_split(self):
        water = AddOn.objects.create(venue=self.venue, name="Water", price=Decimal("50"))
        set_order(self.booking, [{"addon": water.id, "quantity": 10}])
        self.booking.refresh_from_db()

        result = preview(self.booking, 4)
        self.assertEqual(result["total_due"], Decimal("2000.00"))
        self.assertEqual(result["parts"], [Decimal("500")] * 4)

    def test_an_uneven_split_says_so(self):
        self.assertTrue(preview(self.booking, 7)["uneven"])
        self.assertFalse(preview(self.booking, 3)["uneven"])


class RecordingTests(SplitBase):
    def parts(self, ways=3, **kw):
        return [
            {"amount": str(p), "name": f"Player {i + 1}", **kw}
            for i, p in enumerate(even_split(self.booking.balance, ways))
        ]

    def test_a_split_becomes_one_payment_each(self):
        record_split(self.booking, self.parts(3), by=self.staff)
        self.assertEqual(Payment.objects.count(), 3)

    def test_a_split_settles_the_booking(self):
        result = record_split(self.booking, self.parts(3), by=self.staff)
        self.assertEqual(result["balance"], Decimal("0.00"))
        self.assertEqual(result["payment_status"], "paid")

    def test_each_payment_names_who_paid(self):
        record_split(self.booking, self.parts(2), by=self.staff)
        notes = [p.note for p in Payment.objects.all()]
        self.assertTrue(any("Player 1" in n for n in notes))
        self.assertTrue(all("Split" in n for n in notes))

    def test_the_parts_can_use_different_methods(self):
        parts = self.parts(2)
        parts[0]["method"] = Method.ESEWA
        record_split(self.booking, parts, by=self.staff)

        self.assertEqual(Payment.objects.filter(method=Method.ESEWA).count(), 1)
        self.assertEqual(Payment.objects.filter(method=Method.CASH).count(), 1)

    def test_uneven_amounts_are_allowed(self):
        # Loser pays: one person covers more than a fair share.
        record_split(
            self.booking,
            [{"amount": "1000", "name": "Loser"}, {"amount": "500", "name": "Winner"}],
            by=self.staff,
        )
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.balance, Decimal("0.00"))

    def test_a_part_of_zero_is_refused(self):
        with self.assertRaises(ValidationError):
            record_split(self.booking, [{"amount": "0"}, {"amount": "1500"}])

    def test_a_bad_method_is_refused(self):
        with self.assertRaises(ValidationError):
            record_split(self.booking, [{"amount": "1500", "method": "barter"}])

    def test_a_missing_amount_is_refused(self):
        with self.assertRaises(ValidationError):
            record_split(self.booking, [{"name": "Nobody"}])

    def test_a_refused_split_records_nothing(self):
        # One transaction: half a split is worse than none.
        with self.assertRaises(ValidationError):
            record_split(self.booking, [{"amount": "500"}, {"amount": "0"}])
        self.assertEqual(Payment.objects.count(), 0)

    def test_a_split_sends_no_texts(self):
        from apps.notifications.models import Notification

        record_split(self.booking, self.parts(4), by=self.staff)
        # Everyone is standing at the counter.
        self.assertEqual(Notification.objects.count(), 0)


class SplitApiTests(SplitBase):
    def test_staff_can_preview_a_split(self):
        r = self.client_for(self.staff).get(f"{self.url()}?ways=4")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(len(r.data["parts"]), 4)
        self.assertEqual(sum(r.data["parts"]), Decimal("1500.00"))

    def test_staff_can_record_a_split(self):
        r = self.client_for(self.staff).post(
            self.url(),
            {"parts": [{"amount": "750", "name": "A"}, {"amount": "750", "name": "B"}]},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["payments"], 2)
        self.assertEqual(r.data["payment_status"], "paid")

    def test_a_bad_split_is_refused_cleanly(self):
        r = self.client_for(self.staff).post(
            self.url(), {"parts": [{"amount": "-5"}]}, format="json"
        )
        self.assertEqual(r.status_code, 400)

    def test_an_outsider_cannot_split(self):
        r = self.client_for(self.outsider).get(self.url())
        self.assertEqual(r.status_code, 403)

    def test_another_venues_booking_is_out_of_reach(self):
        other = Venue.objects.create(name="Prime Futsal")
        r = self.client_for(self.staff).get(
            f"/api/admin/venues/{other.pk}/bookings/{self.booking.pk}/split/"
        )
        self.assertEqual(r.status_code, 403)

    def test_a_nonsense_ways_falls_back(self):
        r = self.client_for(self.staff).get(f"{self.url()}?ways=banana")
        self.assertEqual(r.data["ways"], 2)
