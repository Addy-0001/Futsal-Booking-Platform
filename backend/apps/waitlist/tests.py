from datetime import datetime, time, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Membership, PlatformRole, User, VenueRole
from apps.accounts.serializers import issue_tokens
from apps.bookings.models import BlockedSlot
from apps.bookings.services import create_booking
from apps.notifications.models import Event, Notification
from apps.notifications.services import ensure_templates
from apps.pricing.models import PriceRule
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .models import WaitlistEntry, WaitStatus
from .services import expire_past, join, leave, slot_freed

PW = "correct-horse-9"


class WaitBase(TestCase):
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

        self.holder = User.objects.create_user(phone="9802400001", password=PW)
        self.waiter = User.objects.create_user(phone="9802400002", password=PW)
        self.other = User.objects.create_user(phone="9741500001", password=PW)
        self.owner = User.objects.create_user(phone="9861300001", password=PW)
        Membership.objects.create(user=self.owner, venue=self.venue, role=VenueRole.OWNER)

        self.start, self.end = self.slot()
        self.booking = create_booking(self.court, self.start, self.end, user=self.holder)

    def slot(self, days=3, hour=19):
        tz = timezone.get_current_timezone()
        day = (timezone.localtime(timezone.now()) + timedelta(days=days)).date()
        start = timezone.make_aware(datetime.combine(day, time(hour)), tz)
        return start, start + timedelta(hours=1)

    def client_for(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return c


class JoinTests(WaitBase):
    def test_a_taken_slot_can_be_queued_for(self):
        entry = join(self.court, self.start, self.end, self.waiter)
        self.assertEqual(entry.status, WaitStatus.WAITING)
        self.assertTrue(entry.is_open)

    def test_queueing_reserves_nothing(self):
        join(self.court, self.start, self.end, self.waiter)
        from apps.bookings.models import Booking

        self.assertEqual(Booking.objects.count(), 1)

    def test_the_player_is_told_they_are_on_the_list(self):
        join(self.court, self.start, self.end, self.waiter)
        self.assertTrue(Notification.objects.filter(event=Event.WAITLIST_JOINED).exists())

    def test_a_free_slot_is_refused(self):
        free_start, free_end = self.slot(days=4)
        with self.assertRaises(ValidationError):
            join(self.court, free_start, free_end, self.waiter)

    def test_queueing_twice_is_refused(self):
        join(self.court, self.start, self.end, self.waiter)
        with self.assertRaises(ValidationError):
            join(self.court, self.start, self.end, self.waiter)

    def test_a_closed_entry_can_be_rejoined(self):
        entry = join(self.court, self.start, self.end, self.waiter)
        leave(entry)
        again = join(self.court, self.start, self.end, self.waiter)
        self.assertEqual(again.pk, entry.pk)
        self.assertEqual(again.status, WaitStatus.WAITING)

    def test_a_slot_outside_opening_hours_is_refused(self):
        tz = timezone.get_current_timezone()
        day = (timezone.localtime(timezone.now()) + timedelta(days=3)).date()
        start = timezone.make_aware(datetime.combine(day, time(23)), tz)
        with self.assertRaises(ValidationError):
            join(self.court, start, start + timedelta(hours=1), self.waiter)

    def test_a_blocked_slot_can_be_queued_for(self):
        # Maintenance gets cancelled sometimes, so the queue is still useful.
        start, end = self.slot(days=5)
        BlockedSlot.objects.create(court=self.court, start_at=start, end_at=end)
        entry = join(self.court, start, end, self.waiter)
        self.assertTrue(entry.is_open)


class FreeingTests(WaitBase):
    def test_cancelling_tells_everyone_waiting(self):
        join(self.court, self.start, self.end, self.waiter)
        join(self.court, self.start, self.end, self.other)

        self.booking.cancel()

        told = Notification.objects.filter(event=Event.WAITLIST_SLOT_FREE)
        self.assertEqual(told.count(), 2)
        self.assertEqual(
            WaitlistEntry.objects.filter(status=WaitStatus.NOTIFIED).count(), 2
        )

    def test_nobody_gets_an_exclusive_hold(self):
        join(self.court, self.start, self.end, self.waiter)
        join(self.court, self.start, self.end, self.other)
        self.booking.cancel()

        # First to book wins; the other simply loses the race.
        create_booking(self.court, self.start, self.end, user=self.other)
        from apps.bookings.services import is_free

        self.assertFalse(is_free(self.court, self.start, self.end))

    def test_a_waiter_on_a_half_is_told_when_the_full_pitch_frees(self):
        join(self.half, self.start, self.end, self.waiter)
        self.booking.cancel()
        self.assertEqual(
            Notification.objects.filter(event=Event.WAITLIST_SLOT_FREE).count(), 1
        )

    def test_no_false_alarm_while_something_still_blocks_it(self):
        second = create_booking(self.half, *self.slot(days=6), user=self.holder)
        join(self.half, second.start_at, second.end_at, self.waiter)
        BlockedSlot.objects.create(
            court=self.half, start_at=second.start_at, end_at=second.end_at
        )

        second.cancel()
        self.assertEqual(
            Notification.objects.filter(event=Event.WAITLIST_SLOT_FREE).count(), 0
        )

    def test_a_slot_that_already_started_tells_nobody(self):
        entry = join(self.court, self.start, self.end, self.waiter)
        WaitlistEntry.objects.filter(pk=entry.pk).update(
            start_at=timezone.now() - timedelta(hours=1)
        )
        self.assertEqual(slot_freed(self.court, self.start, self.end), 0)

    def test_booking_the_slot_closes_your_own_entry(self):
        entry = join(self.court, self.start, self.end, self.waiter)
        self.booking.cancel()
        create_booking(self.court, self.start, self.end, user=self.waiter)

        entry.refresh_from_db()
        self.assertEqual(entry.status, WaitStatus.BOOKED)

    def test_somebody_elses_booking_leaves_your_entry_open(self):
        entry = join(self.court, self.start, self.end, self.waiter)
        self.booking.cancel()
        create_booking(self.court, self.start, self.end, user=self.other)

        entry.refresh_from_db()
        self.assertEqual(entry.status, WaitStatus.NOTIFIED)

    def test_a_walk_in_booking_closes_nobodys_entry(self):
        entry = join(self.court, self.start, self.end, self.waiter)
        self.booking.cancel()
        create_booking(self.court, self.start, self.end, guest_name="Walk-in")

        entry.refresh_from_db()
        self.assertEqual(entry.status, WaitStatus.NOTIFIED)


class SweepTests(WaitBase):
    def test_entries_for_past_slots_are_closed(self):
        entry = join(self.court, self.start, self.end, self.waiter)
        WaitlistEntry.objects.filter(pk=entry.pk).update(
            start_at=timezone.now() - timedelta(hours=2)
        )
        self.assertEqual(expire_past(), 1)

        entry.refresh_from_db()
        self.assertEqual(entry.status, WaitStatus.EXPIRED)

    def test_a_future_entry_is_left_alone(self):
        join(self.court, self.start, self.end, self.waiter)
        self.assertEqual(expire_past(), 0)


class WaitlistApiTests(WaitBase):
    def test_a_player_can_queue_and_leave(self):
        c = self.client_for(self.waiter)
        r = c.post(
            "/api/waitlist/",
            {
                "court": self.court.pk,
                "start_at": self.start.isoformat(),
                "end_at": self.end.isoformat(),
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)

        left = c.post(f"/api/waitlist/{r.data['id']}/leave/")
        self.assertEqual(left.data["status"], WaitStatus.LEFT)

    def test_queueing_needs_signing_in(self):
        r = APIClient().post("/api/waitlist/", {}, format="json")
        self.assertEqual(r.status_code, 401)

    def test_a_player_only_sees_their_own(self):
        join(self.court, self.start, self.end, self.waiter)
        r = self.client_for(self.other).get("/api/waitlist/")
        self.assertEqual(r.data, [])

    def test_the_venue_sees_who_is_waiting_and_the_demand(self):
        join(self.court, self.start, self.end, self.waiter)
        join(self.court, self.start, self.end, self.other)

        r = self.client_for(self.owner).get(f"/api/admin/venues/{self.venue.pk}/waitlist/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data["entries"]), 2)
        self.assertEqual(r.data["demand"][0]["waiting"], 2)

    def test_an_outsider_cannot_see_a_venues_waitlist(self):
        r = self.client_for(self.other).get(f"/api/admin/venues/{self.venue.pk}/waitlist/")
        self.assertEqual(r.status_code, 403)

    def test_an_operator_can_remove_an_entry(self):
        entry = join(self.court, self.start, self.end, self.waiter)
        boss = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )
        r = self.client_for(boss).delete(f"/api/platform/waitlist/{entry.pk}/")
        self.assertEqual(r.status_code, 204)

        entry.refresh_from_db()
        self.assertEqual(entry.status, WaitStatus.LEFT)

    def test_that_removal_is_audited(self):
        from apps.platformops.models import AuditEvent

        entry = join(self.court, self.start, self.end, self.waiter)
        boss = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )
        self.client_for(boss).delete(f"/api/platform/waitlist/{entry.pk}/")
        self.assertTrue(AuditEvent.objects.filter(action="waitlist.remove").exists())
