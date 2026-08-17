from datetime import datetime, time, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.models import Booking
from apps.bookings.services import create_booking
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .models import AppliesOn, Holiday, PriceRule, RuleKind
from .payments import Method, Payment
from .services import advance_due, quote

PW = "correct-horse-9"


def at(d, hour, minute=0):
    return timezone.make_aware(
        datetime.combine(d, time(hour, minute)), timezone.get_current_timezone()
    )


class PricingBase(TestCase):
    def setUp(self):
        self.sport = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(name="Bhaktapur Futsal")
        for wd in range(7):
            OpeningHours.objects.create(
                venue=self.venue, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        self.court = Court.objects.create(venue=self.venue, sport=self.sport, name="Full Pitch")

        # The brackets from the brief: 1200 morning, 1000 day, 1500 evening.
        self.morning = PriceRule.objects.create(
            venue=self.venue,
            name="Morning",
            amount=Decimal("1200"),
            starts_at=time(6),
            ends_at=time(11),
        )
        self.day_rate = PriceRule.objects.create(
            venue=self.venue,
            name="Daytime",
            amount=Decimal("1000"),
            starts_at=time(11),
            ends_at=time(17),
        )
        self.evening = PriceRule.objects.create(
            venue=self.venue,
            name="Evening",
            amount=Decimal("1500"),
            starts_at=time(17),
            ends_at=time(22),
        )

        # Next Monday, so weekday-specific tests are deterministic.
        d = timezone.localtime(timezone.now()).date() + timedelta(days=1)
        while d.weekday() != 0:
            d += timedelta(days=1)
        self.monday = d
        self.saturday = d + timedelta(days=5)

    def price(self, hour, on=None, hours=1):
        day = on or self.monday
        return quote(self.court, at(day, hour), at(day, hour + hours))


class BracketTests(PricingBase):
    def test_each_bracket_charges_its_own_rate(self):
        self.assertEqual(self.price(7)["amount"], Decimal("1200.00"))
        self.assertEqual(self.price(13)["amount"], Decimal("1000.00"))
        self.assertEqual(self.price(19)["amount"], Decimal("1500.00"))

    def test_rate_is_hourly_and_scales_with_length(self):
        self.assertEqual(self.price(19, hours=2)["amount"], Decimal("3000.00"))

    def test_half_hour_is_charged_pro_rata(self):
        priced = quote(self.court, at(self.monday, 19), at(self.monday, 19, 30))
        self.assertEqual(priced["amount"], Decimal("750.00"))

    def test_bracket_boundaries_do_not_overlap(self):
        # 11:00 belongs to daytime, not to the morning rule that ends at 11:00.
        self.assertEqual(self.price(11)["amount"], Decimal("1000.00"))

    def test_unpriced_time_returns_none_not_zero(self):
        PriceRule.objects.all().delete()
        priced = self.price(13)
        self.assertIsNone(priced["amount"])
        self.assertIn("No rate", priced["breakdown"]["reason"])

    def test_breakdown_explains_the_charge(self):
        b = self.price(19, hours=2)["breakdown"]
        self.assertEqual(b["base_rule"], "Evening")
        self.assertEqual(b["hourly_rate"], "1500.00")
        self.assertEqual(b["hours"], "2")
        self.assertEqual(b["total"], "3000.00")


class SurchargeTests(PricingBase):
    def test_holiday_doubles_the_bracket_rate(self):
        Holiday.objects.create(venue=self.venue, date=self.monday, name="Dashain")
        PriceRule.objects.create(
            venue=self.venue,
            name="Holiday",
            kind=RuleKind.SURCHARGE,
            applies_on=AppliesOn.HOLIDAY,
            multiplier=Decimal("2"),
        )
        self.assertEqual(self.price(19)["amount"], Decimal("3000.00"))
        # A normal day is untouched.
        self.assertEqual(self.price(19, on=self.monday + timedelta(days=1))["amount"],
                         Decimal("1500.00"))

    def test_saturday_surcharge_applies_only_on_saturday(self):
        PriceRule.objects.create(
            venue=self.venue,
            name="Weekend",
            kind=RuleKind.SURCHARGE,
            applies_on=AppliesOn.WEEKDAYS,
            weekdays=[5],
            multiplier=Decimal("1.5"),
        )
        self.assertEqual(self.price(13, on=self.saturday)["amount"], Decimal("1500.00"))
        self.assertEqual(self.price(13, on=self.monday)["amount"], Decimal("1000.00"))

    def test_surcharges_compound(self):
        Holiday.objects.create(venue=self.venue, date=self.saturday, name="Holiday Saturday")
        PriceRule.objects.create(
            venue=self.venue,
            kind=RuleKind.SURCHARGE,
            applies_on=AppliesOn.HOLIDAY,
            multiplier=Decimal("2"),
        )
        PriceRule.objects.create(
            venue=self.venue,
            kind=RuleKind.SURCHARGE,
            applies_on=AppliesOn.WEEKDAYS,
            weekdays=[5],
            multiplier=Decimal("1.5"),
        )
        # 1000 daytime, doubled for the holiday, then 1.5x for Saturday.
        self.assertEqual(self.price(13, on=self.saturday)["amount"], Decimal("3000.00"))

    def test_holidays_are_per_venue(self):
        other = Venue.objects.create(name="Prime Futsal")
        Holiday.objects.create(venue=other, date=self.monday, name="Their holiday")
        PriceRule.objects.create(
            venue=self.venue,
            kind=RuleKind.SURCHARGE,
            applies_on=AppliesOn.HOLIDAY,
            multiplier=Decimal("2"),
        )
        self.assertEqual(self.price(19)["amount"], Decimal("1500.00"))


class OverrideTests(PricingBase):
    """A fixed price replaces the bracket and ignores every surcharge."""

    def setUp(self):
        super().setUp()
        Holiday.objects.create(venue=self.venue, date=self.monday, name="Dashain")
        self.holiday_surcharge = PriceRule.objects.create(
            venue=self.venue,
            name="Holiday",
            kind=RuleKind.SURCHARGE,
            applies_on=AppliesOn.HOLIDAY,
            multiplier=Decimal("2"),
        )

    def test_surcharge_applies_without_an_override(self):
        # 1500 evening, doubled for the holiday.
        self.assertEqual(self.price(19)["amount"], Decimal("3000.00"))

    def test_override_replaces_the_bracket_and_skips_surcharges(self):
        PriceRule.objects.create(
            venue=self.venue,
            name="Dashain flat rate",
            kind=RuleKind.OVERRIDE,
            applies_on=AppliesOn.HOLIDAY,
            amount=Decimal("2500"),
        )
        priced = self.price(19)
        # Not 1500x2, and not 2500x2. Just 2500.
        self.assertEqual(priced["amount"], Decimal("2500.00"))
        self.assertTrue(priced["breakdown"]["fixed_price"])
        self.assertEqual(priced["breakdown"]["surcharges"], [])

    def test_breakdown_names_the_surcharges_it_ignored(self):
        PriceRule.objects.create(
            venue=self.venue,
            name="Dashain flat rate",
            kind=RuleKind.OVERRIDE,
            applies_on=AppliesOn.HOLIDAY,
            amount=Decimal("2500"),
        )
        self.assertEqual(self.price(19)["breakdown"]["surcharges_skipped"], ["Holiday"])

    def test_override_is_still_hourly(self):
        PriceRule.objects.create(
            venue=self.venue,
            kind=RuleKind.OVERRIDE,
            applies_on=AppliesOn.HOLIDAY,
            amount=Decimal("2500"),
        )
        self.assertEqual(self.price(19, hours=2)["amount"], Decimal("5000.00"))

    def test_override_only_applies_when_its_own_conditions_match(self):
        PriceRule.objects.create(
            venue=self.venue,
            kind=RuleKind.OVERRIDE,
            applies_on=AppliesOn.HOLIDAY,
            amount=Decimal("2500"),
        )
        # A normal day falls through to the bracket, un-surcharged.
        ordinary = self.monday + timedelta(days=1)
        self.assertEqual(self.price(19, on=ordinary)["amount"], Decimal("1500.00"))

    def test_override_can_be_scoped_to_a_time_window(self):
        PriceRule.objects.create(
            venue=self.venue,
            kind=RuleKind.OVERRIDE,
            amount=Decimal("500"),
            starts_at=time(6),
            ends_at=time(9),
        )
        self.assertEqual(self.price(7)["amount"], Decimal("500.00"))
        # Outside the window the normal bracket plus holiday surcharge applies.
        self.assertEqual(self.price(19)["amount"], Decimal("3000.00"))

    def test_most_specific_override_wins(self):
        PriceRule.objects.create(
            venue=self.venue, kind=RuleKind.OVERRIDE, amount=Decimal("2000")
        )
        PriceRule.objects.create(
            venue=self.venue,
            court=self.court,
            kind=RuleKind.OVERRIDE,
            amount=Decimal("2800"),
        )
        self.assertEqual(self.price(19)["amount"], Decimal("2800.00"))

    def test_override_beats_a_more_specific_base(self):
        """A court-level base still loses to a venue-wide fixed price.

        Fixed price means fixed: it is the venue saying "charge exactly this".
        """
        PriceRule.objects.create(
            venue=self.venue,
            court=self.court,
            name="Show court",
            amount=Decimal("9000"),
            starts_at=time(17),
            ends_at=time(22),
        )
        PriceRule.objects.create(
            venue=self.venue, kind=RuleKind.OVERRIDE, amount=Decimal("2000")
        )
        self.assertEqual(self.price(19)["amount"], Decimal("2000.00"))

    def test_override_needs_an_amount(self):
        with self.assertRaises(ValidationError):
            PriceRule.objects.create(venue=self.venue, kind=RuleKind.OVERRIDE)

    def test_inactive_override_falls_back_to_the_bracket(self):
        rule = PriceRule.objects.create(
            venue=self.venue,
            kind=RuleKind.OVERRIDE,
            applies_on=AppliesOn.HOLIDAY,
            amount=Decimal("2500"),
        )
        rule.is_active = False
        rule.save()
        self.assertEqual(self.price(19)["amount"], Decimal("3000.00"))


class SpecificityTests(PricingBase):
    def test_court_rule_beats_venue_rule(self):
        PriceRule.objects.create(
            venue=self.venue,
            court=self.court,
            name="Show court evening",
            amount=Decimal("2000"),
            starts_at=time(17),
            ends_at=time(22),
        )
        self.assertEqual(self.price(19)["amount"], Decimal("2000.00"))

    def test_other_courts_keep_the_venue_rate(self):
        other = Court.objects.create(venue=self.venue, sport=self.sport, name="Court 2")
        PriceRule.objects.create(
            venue=self.venue,
            court=self.court,
            amount=Decimal("2000"),
            starts_at=time(17),
            ends_at=time(22),
        )
        priced = quote(other, at(self.monday, 19), at(self.monday, 20))
        self.assertEqual(priced["amount"], Decimal("1500.00"))

    def test_weekday_rule_beats_everyday_rule(self):
        PriceRule.objects.create(
            venue=self.venue,
            name="Monday deal",
            amount=Decimal("800"),
            applies_on=AppliesOn.WEEKDAYS,
            weekdays=[0],
            starts_at=time(17),
            ends_at=time(22),
        )
        self.assertEqual(self.price(19)["amount"], Decimal("800.00"))

    def test_equally_specific_rules_take_the_higher_rate(self):
        # Two overlapping venue-wide evening rules: never undercharge by accident.
        PriceRule.objects.create(
            venue=self.venue, amount=Decimal("1800"), starts_at=time(17), ends_at=time(22)
        )
        self.assertEqual(self.price(19)["amount"], Decimal("1800.00"))

    def test_inactive_rules_are_ignored(self):
        self.evening.is_active = False
        self.evening.save()
        self.assertIsNone(self.price(19)["amount"])


class RuleValidationTests(PricingBase):
    def test_base_rule_needs_an_amount(self):
        with self.assertRaises(ValidationError):
            PriceRule.objects.create(venue=self.venue, kind=RuleKind.BASE)

    def test_surcharge_needs_a_multiplier(self):
        with self.assertRaises(ValidationError):
            PriceRule.objects.create(venue=self.venue, kind=RuleKind.SURCHARGE)

    def test_weekday_rule_needs_days(self):
        with self.assertRaises(ValidationError):
            PriceRule.objects.create(
                venue=self.venue,
                amount=Decimal("100"),
                applies_on=AppliesOn.WEEKDAYS,
                weekdays=[],
            )

    def test_window_needs_both_ends(self):
        with self.assertRaises(ValidationError):
            PriceRule.objects.create(
                venue=self.venue, amount=Decimal("100"), starts_at=time(6)
            )

    def test_window_must_end_after_it_starts(self):
        with self.assertRaises(ValidationError):
            PriceRule.objects.create(
                venue=self.venue, amount=Decimal("100"), starts_at=time(18), ends_at=time(9)
            )

    def test_court_must_belong_to_the_venue(self):
        other = Venue.objects.create(name="Prime Futsal")
        stray = Court.objects.create(venue=other, sport=self.sport, name="Court 1")
        with self.assertRaises(ValidationError):
            PriceRule.objects.create(venue=self.venue, court=stray, amount=Decimal("100"))


class BookingPriceTests(PricingBase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user(phone="9841234567", password=PW)

    def test_booking_snapshots_its_price(self):
        booking = create_booking(
            self.court, at(self.monday, 19), at(self.monday, 20), user=self.user
        )
        self.assertEqual(booking.price, Decimal("1500.00"))
        self.assertEqual(booking.price_breakdown["base_rule"], "Evening")

    def test_changing_rates_later_does_not_rewrite_old_bookings(self):
        booking = create_booking(
            self.court, at(self.monday, 19), at(self.monday, 20), user=self.user
        )
        self.evening.amount = Decimal("9999")
        self.evening.save()
        booking.refresh_from_db()
        self.assertEqual(booking.price, Decimal("1500.00"))

    def test_booking_without_pricing_is_allowed_but_unpriced(self):
        PriceRule.objects.all().delete()
        booking = create_booking(
            self.court, at(self.monday, 19), at(self.monday, 20), user=self.user
        )
        self.assertIsNone(booking.price)
        self.assertEqual(booking.payment_status, "unpriced")


class PaymentTests(PricingBase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user(phone="9841234567", password=PW)
        self.booking = create_booking(
            self.court, at(self.monday, 19), at(self.monday, 20), user=self.user
        )

    def pay(self, amount, **kw):
        return Payment.objects.create(booking=self.booking, amount=Decimal(amount), **kw)

    def test_unpaid_by_default(self):
        self.assertEqual(self.booking.payment_status, "unpaid")
        self.assertEqual(self.booking.balance, Decimal("1500.00"))

    def test_partial_payment(self):
        self.pay("500")
        self.assertEqual(self.booking.payment_status, "partial")
        self.assertEqual(self.booking.balance, Decimal("1000.00"))

    def test_payments_add_up_to_settle(self):
        self.pay("500", is_advance=True)
        self.pay("1000", method=Method.ESEWA)
        self.assertEqual(self.booking.payment_status, "paid")
        self.assertEqual(self.booking.balance, Decimal("0.00"))

    def test_overpayment_reads_as_paid_and_never_negative(self):
        self.pay("2000")
        self.assertEqual(self.booking.payment_status, "paid")
        self.assertEqual(self.booking.balance, Decimal("0.00"))


class AdvanceTests(PricingBase):
    def test_no_advance_by_default(self):
        self.assertEqual(advance_due(self.venue, Decimal("1500")), Decimal("0.00"))

    def test_flat_advance(self):
        self.venue.advance_type = "flat"
        self.venue.advance_value = Decimal("500")
        self.assertEqual(advance_due(self.venue, Decimal("1500")), Decimal("500.00"))

    def test_flat_advance_never_exceeds_the_total(self):
        self.venue.advance_type = "flat"
        self.venue.advance_value = Decimal("2000")
        self.assertEqual(advance_due(self.venue, Decimal("1500")), Decimal("1500.00"))

    def test_percentage_advance(self):
        self.venue.advance_type = "percent"
        self.venue.advance_value = Decimal("30")
        self.assertEqual(advance_due(self.venue, Decimal("1500")), Decimal("450.00"))

    def test_unpriced_booking_owes_no_advance(self):
        self.venue.advance_type = "percent"
        self.venue.advance_value = Decimal("30")
        self.assertEqual(advance_due(self.venue, None), Decimal("0.00"))

    def test_booking_records_the_advance_expected(self):
        self.venue.advance_type = "percent"
        self.venue.advance_value = Decimal("30")
        self.venue.save()
        user = User.objects.create_user(phone="9841234567", password=PW)
        booking = create_booking(
            self.court, at(self.monday, 19), at(self.monday, 20), user=user
        )
        self.assertEqual(booking.advance_due, Decimal("450.00"))
        self.assertEqual(Booking.objects.get(pk=booking.pk).advance_due, Decimal("450.00"))
