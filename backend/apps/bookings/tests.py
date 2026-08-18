from datetime import date, datetime, time, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .models import BlockedSlot, Booking, Status
from .services import SlotUnavailable, create_booking, day_slots, is_free


def at(d, hour, minute=0):
    return timezone.make_aware(
        datetime.combine(d, time(hour, minute)), timezone.get_current_timezone()
    )


class CourtTreeTests(TestCase):
    """Bhaktapur: one pitch bookable as a single 7-a-side or two 5-a-sides."""

    def setUp(self):
        self.futsal = Sport.objects.create(name="Futsal")
        self.venue = Venue.objects.create(name="Bhaktapur Futsal", city="Bhaktapur")
        self.full = Court.objects.create(
            venue=self.venue, sport=self.futsal, name="Full pitch", format="7-a-side"
        )
        self.a = Court.objects.create(
            venue=self.venue, sport=self.futsal, name="Half A", format="5-a-side", parent=self.full
        )
        self.b = Court.objects.create(
            venue=self.venue, sport=self.futsal, name="Half B", format="5-a-side", parent=self.full
        )

    def test_family_includes_ancestors_and_descendants_but_not_siblings(self):
        self.assertEqual(self.full.family_ids(), {self.full.pk, self.a.pk, self.b.pk})
        self.assertEqual(self.a.family_ids(), {self.a.pk, self.full.pk})
        self.assertNotIn(self.b.pk, self.a.family_ids())

    def test_root(self):
        self.assertEqual(self.a.root(), self.full)
        self.assertEqual(self.full.root(), self.full)

    def test_parent_must_be_same_venue(self):
        other = Venue.objects.create(name="Prime Futsal")
        stray = Court(venue=other, sport=self.futsal, name="Court 1", parent=self.full)
        with self.assertRaises(ValidationError):
            stray.full_clean()

    def test_cycles_rejected(self):
        self.full.parent = self.a
        with self.assertRaises(ValidationError):
            self.full.full_clean()

    def test_deep_tree_walks_all_levels(self):
        quarter = Court.objects.create(
            venue=self.venue, sport=self.futsal, name="Quarter A1", parent=self.a
        )
        self.assertEqual(
            self.full.family_ids(), {self.full.pk, self.a.pk, self.b.pk, quarter.pk}
        )
        self.assertEqual(quarter.family_ids(), {quarter.pk, self.a.pk, self.full.pk})


class ConflictTests(TestCase):
    def setUp(self):
        self.futsal = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(name="Bhaktapur Futsal")
        for wd in range(7):
            OpeningHours.objects.create(
                venue=self.venue, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        self.full = Court.objects.create(
            venue=self.venue, sport=self.futsal, name="Full pitch", format="7-a-side"
        )
        self.a = Court.objects.create(
            venue=self.venue, sport=self.futsal, name="Half A", parent=self.full
        )
        self.b = Court.objects.create(
            venue=self.venue, sport=self.futsal, name="Half B", parent=self.full
        )
        self.user = User.objects.create_user(phone="9841234567", password="correct-horse-9")
        self.day = (timezone.localtime(timezone.now()) + timedelta(days=2)).date()

    def book(self, court, h1, h2, **kw):
        return create_booking(court, at(self.day, h1), at(self.day, h2), user=self.user, **kw)

    # The two rules from the brief, stated directly.

    def test_booking_a_half_blocks_the_full_pitch(self):
        self.book(self.a, 13, 14)
        self.assertFalse(is_free(self.full, at(self.day, 13), at(self.day, 14)))
        with self.assertRaises(SlotUnavailable):
            self.book(self.full, 13, 14)

    def test_booking_the_full_pitch_blocks_both_halves(self):
        self.book(self.full, 13, 14)
        for half in (self.a, self.b):
            self.assertFalse(is_free(half, at(self.day, 13), at(self.day, 14)))
            with self.assertRaises(SlotUnavailable):
                self.book(half, 13, 14)

    def test_the_two_halves_are_independent(self):
        self.book(self.a, 13, 14)
        self.book(self.b, 13, 14)  # must not raise
        self.assertEqual(Booking.objects.count(), 2)

    def test_adjacent_bookings_do_not_collide(self):
        self.book(self.a, 13, 14)
        self.book(self.a, 14, 15)
        self.assertEqual(Booking.objects.count(), 2)

    def test_partial_overlap_is_a_conflict(self):
        self.book(self.full, 13, 15)
        with self.assertRaises(SlotUnavailable):
            self.book(self.a, 14, 16)

    def test_cancelled_booking_frees_the_slot(self):
        booking = self.book(self.a, 13, 14)
        booking.cancel()
        self.assertTrue(is_free(self.full, at(self.day, 13), at(self.day, 14)))
        self.book(self.full, 13, 14)

    def test_conflict_message_names_the_court_that_holds_it(self):
        self.book(self.full, 13, 14)
        with self.assertRaises(SlotUnavailable) as cm:
            self.book(self.a, 13, 14)
        self.assertIn("Full pitch", str(cm.exception))

    def test_blocked_slot_prevents_booking_across_the_family(self):
        BlockedSlot.objects.create(
            court=self.full, start_at=at(self.day, 16), end_at=at(self.day, 18), reason="Repairs"
        )
        with self.assertRaises(SlotUnavailable):
            self.book(self.a, 16, 17)

    def test_independent_courts_never_interfere(self):
        badminton = Sport.objects.create(name="Badminton")
        solo = Court.objects.create(venue=self.venue, sport=badminton, name="Badminton 1")
        self.book(self.full, 13, 14)
        self.book(solo, 13, 14)
        self.assertEqual(Booking.objects.count(), 2)


class WindowValidationTests(TestCase):
    def setUp(self):
        self.futsal = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(name="Prime Futsal")
        # Open Mon-Sun 06:00-22:00 except Tuesday, which is closed (no row).
        for wd in range(7):
            if wd == 1:
                continue
            OpeningHours.objects.create(
                venue=self.venue, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        self.court = Court.objects.create(venue=self.venue, sport=self.futsal, name="Court 1")
        self.pool = Court.objects.create(
            venue=self.venue, sport=self.futsal, name="Pool", is_bookable=False
        )
        self.user = User.objects.create_user(phone="9841234567", password="correct-horse-9")

    def next_weekday(self, wd):
        d = timezone.localtime(timezone.now()).date() + timedelta(days=1)
        while d.weekday() != wd:
            d += timedelta(days=1)
        return d

    def test_cannot_book_the_past(self):
        past = timezone.now() - timedelta(hours=2)
        with self.assertRaises(ValidationError):
            create_booking(self.court, past, past + timedelta(hours=1), user=self.user)

    def test_cannot_book_outside_opening_hours(self):
        d = self.next_weekday(0)
        with self.assertRaises(ValidationError):
            create_booking(self.court, at(d, 5), at(d, 6), user=self.user)
        with self.assertRaises(ValidationError):
            create_booking(self.court, at(d, 21), at(d, 23), user=self.user)

    def test_cannot_book_on_a_closed_day(self):
        tuesday = self.next_weekday(1)
        with self.assertRaises(ValidationError):
            create_booking(self.court, at(tuesday, 13), at(tuesday, 14), user=self.user)

    def test_non_bookable_court_is_refused(self):
        d = self.next_weekday(0)
        with self.assertRaises(ValidationError):
            create_booking(self.pool, at(d, 13), at(d, 14), user=self.user)

    def test_duration_must_match_the_court_block_size(self):
        d = self.next_weekday(0)
        with self.assertRaises(ValidationError):
            create_booking(self.court, at(d, 13), at(d, 13, 30), user=self.user)

    def test_end_must_follow_start(self):
        d = self.next_weekday(0)
        with self.assertRaises(ValidationError):
            create_booking(self.court, at(d, 14), at(d, 13), user=self.user)


class DaySlotTests(TestCase):
    def setUp(self):
        self.futsal = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(name="Bhaktapur Futsal")
        for wd in range(7):
            OpeningHours.objects.create(
                venue=self.venue, weekday=wd, opens_at=time(6), closes_at=time(10)
            )
        self.full = Court.objects.create(venue=self.venue, sport=self.futsal, name="Full pitch")
        self.a = Court.objects.create(
            venue=self.venue, sport=self.futsal, name="Half A", parent=self.full
        )
        self.user = User.objects.create_user(phone="9841234567", password="correct-horse-9")
        self.day = (timezone.localtime(timezone.now()) + timedelta(days=3)).date()

    def test_slots_span_opening_hours(self):
        slots = day_slots(self.a, self.day)
        self.assertEqual(len(slots), 4)
        self.assertTrue(all(s["is_available"] for s in slots))

    def test_slot_taken_by_the_parent_is_marked_and_attributed(self):
        create_booking(self.full, at(self.day, 7), at(self.day, 8), user=self.user)
        slots = day_slots(self.a, self.day)
        taken = [s for s in slots if not s["is_available"]]
        self.assertEqual(len(taken), 1)
        self.assertEqual(taken[0]["reason"], "booked")
        self.assertEqual(taken[0]["held_by"], "Full pitch")

    def test_closed_day_returns_nothing(self):
        OpeningHours.objects.all().delete()
        self.assertEqual(day_slots(self.a, self.day), [])

    def test_non_bookable_court_returns_nothing(self):
        self.a.is_bookable = False
        self.a.save()
        self.assertEqual(day_slots(self.a, self.day), [])

    def test_past_slots_marked_not_available(self):
        # Yesterday, not today: "some of today's slots have ended" is false when
        # the suite runs just after midnight, which made this fail at 00:05.
        yesterday = timezone.localtime(timezone.now()).date() - timedelta(days=1)
        OpeningHours.objects.update(opens_at=time(0), closes_at=time(23))
        slots = day_slots(self.a, yesterday)

        self.assertTrue(slots)
        self.assertTrue(all(s["reason"] == "past" for s in slots))
        self.assertTrue(all(not s["is_available"] for s in slots))


class CancelledBookingTests(TestCase):
    def test_cancel_records_a_timestamp(self):
        sport = Sport.objects.create(name="Futsal")
        venue = Venue.objects.create(name="Prime Futsal")
        OpeningHours.objects.create(
            venue=venue, weekday=date.today().weekday(), opens_at=time(0), closes_at=time(23)
        )
        court = Court.objects.create(venue=venue, sport=sport, name="Court 1")
        b = Booking.objects.create(
            court=court,
            start_at=timezone.now() + timedelta(days=1),
            end_at=timezone.now() + timedelta(days=1, hours=1),
        )
        b.cancel()
        b.refresh_from_db()
        self.assertEqual(b.status, Status.CANCELLED)
        self.assertIsNotNone(b.cancelled_at)
