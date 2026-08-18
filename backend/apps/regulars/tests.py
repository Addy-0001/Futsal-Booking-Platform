from datetime import datetime, time, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.models import BlockedSlot, Booking, Source, Status as BookingStatus
from apps.bookings.services import create_booking, is_free
from apps.notifications.models import Event, Notification
from apps.notifications.services import ensure_templates
from apps.pricing.models import PriceRule
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .models import RegularBooking, RegularStatus, RegularWeek
from .services import (
    HORIZON_WEEKS,
    approve,
    end,
    extend,
    extend_all,
    reject,
    request_regular,
    upcoming_dates,
    week_window,
)

PW = "correct-horse-9"


class RegularBase(TestCase):
    def setUp(self):
        ensure_templates()
        self.sport = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(name="Bhaktapur Futsal")
        for wd in range(7):
            OpeningHours.objects.create(
                venue=self.venue, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        self.court = Court.objects.create(venue=self.venue, sport=self.sport, name="Full Pitch")
        self.half = Court.objects.create(
            venue=self.venue, sport=self.sport, name="Half A", parent=self.court
        )
        PriceRule.objects.create(venue=self.venue, kind="base", amount=Decimal("1500"))
        self.player = User.objects.create_user(phone="9802400001", password=PW)
        self.owner = User.objects.create_user(phone="9841100001", password=PW)

        # Wednesday, so "next Wednesday" is always a real future date.
        self.weekday = 2

    def make(self, **kw):
        kw.setdefault("court", self.court)
        kw.setdefault("user", self.player)
        kw.setdefault("weekday", self.weekday)
        kw.setdefault("start_time", time(19))
        kw.setdefault("end_time", time(20))
        return request_regular(**kw)

    def live(self, **kw):
        regular = self.make(**kw)
        approve(regular, by=self.owner)
        regular.refresh_from_db()
        return regular


class RequestTests(RegularBase):
    def test_a_request_lands_pending_and_holds_nothing(self):
        regular = self.make()
        self.assertEqual(regular.status, RegularStatus.PENDING)
        self.assertEqual(Booking.objects.count(), 0)

    def test_the_player_is_told_it_was_requested(self):
        self.make()
        self.assertTrue(
            Notification.objects.filter(event=Event.REGULAR_REQUESTED).exists()
        )

    def test_a_slot_outside_opening_hours_is_refused(self):
        with self.assertRaises(ValidationError):
            self.make(start_time=time(23), end_time=time(23, 59))

    def test_a_slot_that_is_not_a_whole_block_is_refused(self):
        with self.assertRaises(ValidationError):
            self.make(start_time=time(19), end_time=time(19, 30))

    def test_end_before_start_is_refused(self):
        with self.assertRaises(ValidationError):
            self.make(start_time=time(20), end_time=time(19))

    def test_a_regular_needs_somebody_to_belong_to(self):
        with self.assertRaises(ValidationError):
            self.make(user=None)

    def test_a_venue_can_arrange_one_for_a_walk_in(self):
        regular = self.make(user=None, guest_name="Ramesh", guest_phone="9802400055")
        self.assertEqual(regular.who, "Ramesh")


class ApprovalTests(RegularBase):
    def test_approving_books_the_whole_horizon(self):
        regular = self.make()
        booked, skipped = approve(regular, by=self.owner)

        self.assertEqual(booked, HORIZON_WEEKS)
        self.assertEqual(skipped, 0)
        self.assertEqual(regular.weeks.count(), HORIZON_WEEKS)
        self.assertEqual(Booking.objects.filter(status=BookingStatus.CONFIRMED).count(), 8)

    def test_the_weeks_are_a_week_apart_on_the_right_day(self):
        regular = self.live()
        dates = list(regular.weeks.values_list("on_date", flat=True))

        self.assertTrue(all(d.weekday() == self.weekday for d in dates))
        gaps = {(b - a).days for a, b in zip(dates, dates[1:])}
        self.assertEqual(gaps, {7})

    def test_the_court_is_really_held(self):
        regular = self.live()
        week = regular.weeks.first()
        start, end_at = week_window(regular, week.on_date)
        self.assertFalse(is_free(self.court, start, end_at))

    def test_a_held_week_blocks_the_half_pitch_too(self):
        # The court tree is not bypassed: a regular on the full pitch takes the
        # halves with it.
        regular = self.live()
        week = regular.weeks.first()
        start, end_at = week_window(regular, week.on_date)
        self.assertFalse(is_free(self.half, start, end_at))

    def test_eight_weeks_do_not_send_eight_texts(self):
        regular = self.live()
        self.assertEqual(
            Notification.objects.filter(event=Event.BOOKING_CONFIRMED).count(), 0
        )
        self.assertEqual(
            Notification.objects.filter(event=Event.REGULAR_APPROVED).count(), 1
        )

    def test_each_week_still_gets_its_reminder(self):
        self.live()
        self.assertEqual(
            Notification.objects.filter(event=Event.BOOKING_REMINDER).count(),
            HORIZON_WEEKS,
        )

    def test_approving_twice_is_refused(self):
        regular = self.live()
        with self.assertRaises(ValidationError):
            approve(regular, by=self.owner)

    def test_rejecting_tells_the_player_why(self):
        regular = self.make()
        reject(regular, by=self.owner, reason="That slot is taken by a school.")

        self.assertEqual(regular.status, RegularStatus.REJECTED)
        self.assertEqual(Booking.objects.count(), 0)
        note = Notification.objects.get(event=Event.REGULAR_REJECTED)
        self.assertIn("school", note.body)

    def test_a_running_regular_cannot_be_rejected(self):
        regular = self.live()
        with self.assertRaises(ValidationError):
            reject(regular, by=self.owner)


class PricingTests(RegularBase):
    def test_normal_rates_apply_by_default(self):
        regular = self.live()
        prices = {w.booking.price for w in regular.weeks.select_related("booking")}
        self.assertEqual(prices, {Decimal("1500.00")})

    def test_a_negotiated_rate_overrides_the_price_list(self):
        regular = self.make()
        approve(regular, by=self.owner, rate=Decimal("1200"))

        prices = {w.booking.price for w in regular.weeks.select_related("booking")}
        self.assertEqual(prices, {Decimal("1200.00")})

    def test_the_negotiated_rate_is_what_gets_recorded(self):
        regular = self.make()
        approve(regular, by=self.owner, rate=Decimal("1200"))
        booking = regular.weeks.first().booking
        self.assertEqual(booking.price_breakdown["kind"], "negotiated")

    def test_every_week_earns_commission(self):
        from apps.billing.models import CommissionEntry

        regular = self.live()
        entries = CommissionEntry.objects.filter(
            booking__in=[w.booking_id for w in regular.weeks.all()]
        )
        self.assertEqual(entries.count(), HORIZON_WEEKS)

    def test_weeks_are_online_bookings(self):
        regular = self.live()
        sources = {w.booking.source for w in regular.weeks.select_related("booking")}
        self.assertEqual(sources, {Source.ONLINE})


class ClashTests(RegularBase):
    def blocked_week(self, index=2):
        """Take one upcoming Wednesday off the market before the regular starts."""
        pending = self.make()
        on_date = upcoming_dates(pending, HORIZON_WEEKS)[index]
        tz = timezone.get_current_timezone()
        BlockedSlot.objects.create(
            court=self.court,
            start_at=timezone.make_aware(datetime.combine(on_date, time(19)), tz),
            end_at=timezone.make_aware(datetime.combine(on_date, time(20)), tz),
            reason="Maintenance",
        )
        return pending, on_date

    def test_a_clashing_week_is_skipped_not_fatal(self):
        pending, on_date = self.blocked_week()
        booked, skipped = approve(pending, by=self.owner)

        self.assertEqual(booked, HORIZON_WEEKS - 1)
        self.assertEqual(skipped, 1)
        self.assertEqual(pending.status, RegularStatus.ACTIVE)

    def test_the_skipped_week_says_why(self):
        pending, on_date = self.blocked_week()
        approve(pending, by=self.owner)

        week = pending.weeks.get(on_date=on_date)
        self.assertTrue(week.is_skipped)
        self.assertIsNone(week.booking_id)
        self.assertIn("blocked", week.skipped_reason.lower())

    def test_the_player_is_told_about_the_gap(self):
        pending, _ = self.blocked_week()
        approve(pending, by=self.owner)
        self.assertEqual(
            Notification.objects.filter(event=Event.REGULAR_WEEK_SKIPPED).count(), 1
        )

    def test_somebody_who_booked_first_keeps_the_slot(self):
        pending = self.make()
        on_date = upcoming_dates(pending, HORIZON_WEEKS)[1]
        start, end_at = week_window(pending, on_date)
        other = User.objects.create_user(phone="9802400009", password=PW)
        theirs = create_booking(self.court, start, end_at, user=other)

        approve(pending, by=self.owner)

        theirs.refresh_from_db()
        self.assertEqual(theirs.status, BookingStatus.CONFIRMED)
        self.assertTrue(pending.weeks.get(on_date=on_date).is_skipped)

    def test_a_skipped_week_is_not_retried(self):
        pending, on_date = self.blocked_week()
        approve(pending, by=self.owner)
        BlockedSlot.objects.all().delete()

        booked, skipped = extend(pending)
        self.assertEqual((booked, skipped), (0, 0))
        self.assertTrue(pending.weeks.get(on_date=on_date).is_skipped)


class HorizonTests(RegularBase):
    def test_topping_up_adds_the_weeks_that_rolled_by(self):
        regular = self.live()
        # Simulate two weeks passing by dropping the two nearest.
        for week in regular.weeks.all()[:2]:
            week.booking.delete()
            week.delete()

        booked, _ = extend(regular)
        self.assertEqual(booked, 2)
        self.assertEqual(regular.weeks.count(), HORIZON_WEEKS)

    def test_topping_up_twice_changes_nothing(self):
        regular = self.live()
        self.assertEqual(extend(regular), (0, 0))
        self.assertEqual(regular.weeks.count(), HORIZON_WEEKS)

    def test_only_live_regulars_are_extended(self):
        pending = self.make()
        self.assertEqual(extend(pending), (0, 0))

    def test_the_nightly_run_covers_every_venue(self):
        self.live()
        other = User.objects.create_user(phone="9802400077", password=PW)
        second = self.make(user=other, start_time=time(20), end_time=time(21))
        approve(second, by=self.owner)

        booked, skipped = extend_all()
        self.assertEqual((booked, skipped), (0, 0))

    def test_a_closed_venue_is_left_alone(self):
        regular = self.live()
        regular.weeks.all().delete()
        Booking.objects.all().delete()
        self.venue.is_active = False
        self.venue.save()

        self.assertEqual(extend_all(), (0, 0))


class EndingTests(RegularBase):
    def test_ending_gives_back_every_future_week(self):
        regular = self.live()
        week = regular.weeks.first()
        start, end_at = week_window(regular, week.on_date)

        released = end(regular, by=self.owner, reason="Court closing for resurfacing.")

        self.assertEqual(released, HORIZON_WEEKS)
        self.assertEqual(regular.status, RegularStatus.ENDED)
        self.assertTrue(is_free(self.court, start, end_at))

    def test_ending_sends_one_message_not_eight(self):
        regular = self.live()
        end(regular, by=self.owner)

        self.assertEqual(
            Notification.objects.filter(event=Event.BOOKING_CANCELLED).count(), 0
        )
        self.assertEqual(
            Notification.objects.filter(event=Event.REGULAR_ENDED).count(), 1
        )

    def test_ending_drops_the_reminders(self):
        regular = self.live()
        end(regular, by=self.owner)
        self.assertFalse(
            Notification.objects.filter(
                event=Event.BOOKING_REMINDER, status="pending"
            ).exists()
        )

    def test_ending_credits_the_commission_back(self):
        from apps.billing.models import CommissionEntry

        regular = self.live()
        end(regular, by=self.owner)

        total = sum(e.amount for e in CommissionEntry.objects.all())
        self.assertEqual(total, Decimal("0.00"))

    def test_a_pending_request_can_be_withdrawn(self):
        regular = self.make()
        self.assertEqual(end(regular, by=self.player), 0)
        self.assertEqual(regular.status, RegularStatus.ENDED)

    def test_ending_twice_is_refused(self):
        regular = self.live()
        end(regular, by=self.owner)
        with self.assertRaises(ValidationError):
            end(regular, by=self.owner)

    def test_the_same_slot_can_be_arranged_again_afterwards(self):
        regular = self.live()
        end(regular, by=self.owner)

        again = self.make()
        booked, _ = approve(again, by=self.owner)
        self.assertEqual(booked, HORIZON_WEEKS)


class WeekModelTests(RegularBase):
    def test_a_week_belongs_to_one_regular_once(self):
        regular = self.live()
        week = regular.weeks.first()
        with self.assertRaises(Exception):
            RegularWeek.objects.create(regular=regular, on_date=week.on_date)

    def test_starts_on_pushes_the_first_week_out(self):
        later = timezone.localdate() + timedelta(days=30)
        regular = self.live(starts_on=later)
        self.assertGreaterEqual(regular.weeks.first().on_date, later)

    def test_skipped_count_is_what_the_panel_shows(self):
        regular = self.live()
        RegularBooking.objects.filter(pk=regular.pk).update(status=RegularStatus.ACTIVE)
        regular.weeks.filter(pk=regular.weeks.first().pk).update(
            skipped_reason="Blocked by the venue."
        )
        self.assertEqual(regular.skipped_count, 1)
