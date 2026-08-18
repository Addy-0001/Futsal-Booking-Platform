from datetime import datetime, time, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.billing.models import CommissionEntry
from apps.bookings.services import create_booking
from apps.pricing.models import PriceRule
from apps.pricing.payments import Method, Payment
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .models import AddOn, BookingAddOn
from .services import available_for, quote_order, set_order

PW = "correct-horse-9"


class AddOnBase(TestCase):
    def setUp(self):
        self.futsal = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.badminton = Sport.objects.create(name="Badminton", default_slot_minutes=60)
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
        self.hall = Court.objects.create(
            venue=self.venue, sport=self.badminton, name="Court 1"
        )
        PriceRule.objects.create(venue=self.venue, kind="base", amount=Decimal("1500"))

        self.player = User.objects.create_user(phone="9802400001", password=PW)

        self.bibs = AddOn.objects.create(
            venue=self.venue, name="Bibs", price=Decimal("200"), unit="per set"
        )
        self.water = AddOn.objects.create(
            venue=self.venue, name="Water", price=Decimal("50"), max_per_booking=30
        )
        self.boots = AddOn.objects.create(
            venue=self.venue,
            sport=self.futsal,
            name="Futsal boots",
            price=Decimal("300"),
            unit="per pair",
        )

    def book(self, hours_out=48, court=None):
        tz = timezone.get_current_timezone()
        day = (timezone.localtime(timezone.now()) + timedelta(hours=hours_out)).date()
        start = timezone.make_aware(datetime.combine(day, time(19)), tz)
        return create_booking(
            court or self.court, start, start + timedelta(hours=1), user=self.player
        )

    def order(self, booking, **items):
        lookup = {"bibs": self.bibs, "water": self.water, "boots": self.boots}
        return set_order(
            booking,
            [{"addon": lookup[k].id, "quantity": v} for k, v in items.items()],
        )


class CatalogueTests(AddOnBase):
    def test_a_sport_free_item_shows_on_every_court(self):
        names = {a.name for a in available_for(self.hall)}
        self.assertIn("Bibs", names)
        self.assertIn("Water", names)

    def test_a_sport_item_only_shows_on_its_own_sport(self):
        self.assertIn("Futsal boots", {a.name for a in available_for(self.court)})
        self.assertNotIn("Futsal boots", {a.name for a in available_for(self.hall)})

    def test_a_retired_item_is_not_offered(self):
        self.bibs.is_active = False
        self.bibs.save()
        self.assertNotIn("Bibs", {a.name for a in available_for(self.court)})

    def test_another_venues_items_are_not_offered(self):
        other = Venue.objects.create(name="Prime Futsal")
        AddOn.objects.create(venue=other, name="Towel", price=Decimal("100"))
        self.assertNotIn("Towel", {a.name for a in available_for(self.court)})

    def test_names_are_unique_within_a_venue(self):
        with self.assertRaises(Exception):
            AddOn.objects.create(venue=self.venue, name="Bibs", price=Decimal("10"))

    def test_a_sport_the_venue_does_not_offer_is_refused(self):
        cricket = Sport.objects.create(name="Cricket Net", default_slot_minutes=30)
        item = AddOn(venue=self.venue, sport=cricket, name="Pads", price=Decimal("100"))
        with self.assertRaises(ValidationError):
            item.full_clean()

    def test_the_label_carries_the_unit(self):
        self.assertEqual(self.bibs.label, "Bibs (per set)")
        self.assertEqual(self.water.label, "Water")


class OrderTests(AddOnBase):
    def test_ordering_adds_priced_lines(self):
        booking = self.book()
        self.order(booking, bibs=1, water=4)

        self.assertEqual(booking.addon_lines.count(), 2)
        self.assertEqual(booking.addons_total, Decimal("400.00"))

    def test_a_line_is_charged_once_however_long_the_game(self):
        tz = timezone.get_current_timezone()
        day = (timezone.localtime(timezone.now()) + timedelta(days=3)).date()
        start = timezone.make_aware(datetime.combine(day, time(19)), tz)
        two_hours = create_booking(
            self.court, start, start + timedelta(hours=2), user=self.player
        )
        self.order(two_hours, bibs=1)
        self.assertEqual(two_hours.addons_total, Decimal("200.00"))

    def test_the_total_is_court_time_plus_extras(self):
        booking = self.book()
        self.order(booking, bibs=1)
        self.assertEqual(booking.price, Decimal("1500.00"))
        self.assertEqual(booking.total_due, Decimal("1700.00"))

    def test_setting_an_order_replaces_it(self):
        booking = self.book()
        self.order(booking, bibs=1, water=4)
        self.order(booking, water=2)

        self.assertEqual([l.name_at_time for l in booking.addon_lines.all()], ["Water"])
        self.assertEqual(booking.addons_total, Decimal("100.00"))

    def test_sending_the_same_order_twice_does_not_double_it(self):
        booking = self.book()
        self.order(booking, bibs=2)
        self.order(booking, bibs=2)
        self.assertEqual(booking.addon_lines.count(), 1)
        self.assertEqual(booking.addons_total, Decimal("400.00"))

    def test_zero_drops_a_line(self):
        booking = self.book()
        self.order(booking, bibs=1, water=2)
        self.order(booking, bibs=1, water=0)
        self.assertEqual([l.name_at_time for l in booking.addon_lines.all()], ["Bibs (per set)"])

    def test_an_empty_order_clears_everything(self):
        booking = self.book()
        self.order(booking, bibs=1)
        set_order(booking, [])
        self.assertEqual(booking.addons_total, Decimal("0.00"))

    def test_an_item_for_another_sport_is_refused(self):
        badminton_booking = self.book(court=self.hall, hours_out=72)
        with self.assertRaises(ValidationError):
            set_order(badminton_booking, [{"addon": self.boots.id, "quantity": 1}])

    def test_more_than_the_cap_is_refused(self):
        booking = self.book()
        with self.assertRaises(ValidationError):
            set_order(booking, [{"addon": self.bibs.id, "quantity": 99}])

    def test_a_malformed_line_is_refused(self):
        booking = self.book()
        with self.assertRaises(ValidationError):
            set_order(booking, [{"quantity": 2}])

    def test_a_finished_game_cannot_be_changed_by_a_player(self):
        booking = self.book()
        booking.end_at = timezone.now() - timedelta(hours=1)
        booking.save(update_fields=["end_at"])
        with self.assertRaises(ValidationError):
            set_order(booking, [{"addon": self.water.id, "quantity": 1}])

    def test_staff_may_still_add_to_a_finished_game(self):
        # Somebody buys water at full time; it still has to go on the bill.
        booking = self.book()
        booking.end_at = timezone.now() - timedelta(hours=1)
        booking.save(update_fields=["end_at"])
        set_order(booking, [{"addon": self.water.id, "quantity": 2}], allow_past=True)
        self.assertEqual(booking.addons_total, Decimal("100.00"))


class SnapshotTests(AddOnBase):
    def test_the_price_is_frozen_on_the_line(self):
        booking = self.book()
        self.order(booking, bibs=1)

        self.bibs.price = Decimal("500")
        self.bibs.save()

        booking.refresh_from_db()
        self.assertEqual(booking.addons_total, Decimal("200.00"))

    def test_the_name_is_frozen_too(self):
        booking = self.book()
        self.order(booking, bibs=1)

        self.bibs.name = "Training bibs"
        self.bibs.save()

        self.assertEqual(booking.addon_lines.first().name_at_time, "Bibs (per set)")

    def test_a_sold_item_cannot_be_deleted_out_from_under_a_receipt(self):
        from django.db.models import ProtectedError

        booking = self.book()
        self.order(booking, bibs=1)
        with self.assertRaises(ProtectedError):
            self.bibs.delete()


class MoneyTests(AddOnBase):
    def test_extras_are_owed_at_the_counter(self):
        booking = self.book()
        self.order(booking, bibs=1)
        self.assertEqual(booking.balance, Decimal("1700.00"))
        self.assertEqual(booking.payment_status, "unpaid")

    def test_paying_only_the_court_leaves_the_extras_owed(self):
        booking = self.book()
        self.order(booking, bibs=1)
        Payment.objects.create(
            booking=booking, amount=Decimal("1500"), method=Method.CASH
        )
        booking.refresh_from_db()
        self.assertEqual(booking.payment_status, "partial")
        self.assertEqual(booking.balance, Decimal("200.00"))

    def test_paying_the_whole_total_settles_it(self):
        booking = self.book()
        self.order(booking, bibs=1)
        Payment.objects.create(
            booking=booking, amount=Decimal("1700"), method=Method.CASH
        )
        booking.refresh_from_db()
        self.assertEqual(booking.payment_status, "paid")
        self.assertEqual(booking.balance, Decimal("0.00"))

    def test_extras_earn_the_platform_nothing(self):
        booking = self.book()
        entry = CommissionEntry.objects.get(booking=booking)
        before = entry.amount

        self.order(booking, bibs=1, water=10)

        entry.refresh_from_db()
        self.assertEqual(entry.amount, before)
        self.assertEqual(entry.basis_amount, Decimal("1500.00"))

    def test_an_unpriced_booking_with_extras_still_owes(self):
        PriceRule.objects.all().delete()
        booking = self.book(hours_out=96)
        self.assertIsNone(booking.price)

        self.order(booking, water=2)
        self.assertEqual(booking.total_due, Decimal("100.00"))
        self.assertEqual(booking.payment_status, "unpaid")

    def test_a_booking_with_nothing_on_it_is_unpriced(self):
        PriceRule.objects.all().delete()
        booking = self.book(hours_out=96)
        self.assertEqual(booking.payment_status, "unpriced")
        self.assertEqual(booking.balance, Decimal("0.00"))


class QuoteTests(AddOnBase):
    def test_a_basket_can_be_priced_before_booking(self):
        result = quote_order(
            self.court,
            [{"addon": self.bibs.id, "quantity": 2}, {"addon": self.water.id, "quantity": 3}],
        )
        self.assertEqual(result["total"], Decimal("550.00"))
        self.assertEqual(len(result["lines"]), 2)

    def test_a_quote_ignores_items_for_another_sport(self):
        result = quote_order(self.hall, [{"addon": self.boots.id, "quantity": 1}])
        self.assertEqual(result["total"], 0)
        self.assertEqual(result["lines"], [])

    def test_a_quote_clamps_to_the_cap(self):
        result = quote_order(self.court, [{"addon": self.bibs.id, "quantity": 99}])
        self.assertEqual(result["lines"][0]["quantity"], self.bibs.max_per_booking)

    def test_an_empty_basket_costs_nothing(self):
        self.assertEqual(quote_order(self.court, [])["total"], 0)


class CancellationTests(AddOnBase):
    def test_cancelling_a_booking_takes_its_order_with_it(self):
        booking = self.book()
        self.order(booking, bibs=1)
        booking.cancel()

        # The lines survive as a record of what was ordered, but the booking no
        # longer counts anywhere that filters on blocking statuses.
        self.assertEqual(BookingAddOn.objects.filter(booking=booking).count(), 1)
        self.assertEqual(booking.status, "cancelled")
