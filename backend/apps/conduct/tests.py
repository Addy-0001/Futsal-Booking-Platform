from datetime import datetime, time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Membership, PlatformRole, User, VenueRole
from apps.accounts.serializers import issue_tokens
from apps.bookings.models import Status as BookingStatus
from apps.bookings.services import create_booking
from apps.pricing.models import PriceRule
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .models import ConductRecord, Reason, Severity
from .services import Blacklisted, check, flags_for, lift, no_show_counts

PW = "correct-horse-9"


class ConductBase(TestCase):
    def setUp(self):
        self.sport = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(
            name="Bhaktapur Futsal", notifications_enabled=False
        )
        self.other_venue = Venue.objects.create(
            name="Prime Futsal", notifications_enabled=False
        )
        for venue in (self.venue, self.other_venue):
            for wd in range(7):
                OpeningHours.objects.create(
                    venue=venue, weekday=wd, opens_at=time(6), closes_at=time(22)
                )
        self.court = Court.objects.create(venue=self.venue, sport=self.sport, name="Pitch A")
        self.other_court = Court.objects.create(
            venue=self.other_venue, sport=self.sport, name="Main"
        )
        PriceRule.objects.create(venue=self.venue, kind="base", amount=Decimal("1000"))
        PriceRule.objects.create(venue=self.other_venue, kind="base", amount=Decimal("1000"))

        self.player = User.objects.create_user(phone="9802400001", password=PW)
        self.owner = User.objects.create_user(phone="9861300001", password=PW)
        self.staff = User.objects.create_user(phone="9861300002", password=PW)
        self.boss = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )
        Membership.objects.create(user=self.owner, venue=self.venue, role=VenueRole.OWNER)
        Membership.objects.create(user=self.staff, venue=self.venue, role=VenueRole.STAFF)

    def client_for(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return c

    def ban(self, venue=None, phone=None, **kw):
        return ConductRecord.objects.create(
            venue=venue if venue is not False else None,
            phone=phone or self.player.phone,
            severity=Severity.BAN,
            reason=Reason.NO_SHOW,
            **kw,
        )

    def book(self, court=None, user=None, days=2, hour=19, **kw):
        tz = timezone.get_current_timezone()
        day = (timezone.localtime(timezone.now()) + timedelta(days=days)).date()
        start = timezone.make_aware(datetime.combine(day, time(hour)), tz)
        return create_booking(
            court or self.court,
            start,
            start + timedelta(hours=1),
            user=self.player if user is None else user,
            **kw,
        )


class EnforcementTests(ConductBase):
    def test_a_banned_number_cannot_book(self):
        self.ban(venue=self.venue)
        with self.assertRaises(Blacklisted):
            self.book()

    def test_a_flag_never_blocks_a_booking(self):
        ConductRecord.objects.create(
            venue=self.venue, phone=self.player.phone, severity=Severity.FLAG
        )
        self.assertIsNotNone(self.book())

    def test_a_ban_at_one_venue_leaves_the_others_open(self):
        # One venue's dispute is not grounds for locking someone out of the valley.
        self.ban(venue=self.venue)
        self.assertIsNotNone(self.book(court=self.other_court))

    def test_a_platform_ban_applies_everywhere(self):
        self.ban(venue=None)
        with self.assertRaises(Blacklisted):
            self.book()
        with self.assertRaises(Blacklisted):
            self.book(court=self.other_court, days=3)

    def test_a_walk_in_number_is_checked_too(self):
        self.ban(venue=self.venue, phone="+9779802400055")
        with self.assertRaises(Blacklisted):
            self.book(user=False, guest_name="Ramesh", guest_phone="+9779802400055")

    def test_a_new_account_on_the_same_number_is_still_banned(self):
        # Keyed on the number, which is the point.
        self.ban(venue=self.venue)
        twin = User.objects.create_user(phone="9802400002", password=PW)
        self.assertIsNotNone(self.book(user=twin))

        ConductRecord.objects.create(
            venue=self.venue, phone=twin.phone, severity=Severity.BAN
        )
        with self.assertRaises(Blacklisted):
            self.book(user=twin, days=4)

    def test_an_expired_ban_stops_blocking(self):
        record = self.ban(venue=self.venue)
        ConductRecord.objects.filter(pk=record.pk).update(
            expires_at=timezone.now() - timedelta(days=1)
        )
        self.assertIsNotNone(self.book())

    def test_a_lifted_ban_stops_blocking(self):
        record = self.ban(venue=self.venue)
        lift(record, by=self.owner)
        self.assertIsNotNone(self.book())

    def test_the_refusal_says_when_it_lifts(self):
        self.ban(venue=self.venue, expires_at=timezone.now() + timedelta(days=14))
        with self.assertRaises(Blacklisted) as caught:
            check(self.player.phone, self.venue)
        self.assertIn("lifts on", str(caught.exception))

    def test_an_unknown_number_is_fine(self):
        self.assertIsNone(check("+9779800000000", self.venue))

    def test_no_phone_is_fine(self):
        self.assertIsNone(check("", self.venue))


class VisibilityTests(ConductBase):
    def test_staff_see_a_venues_own_flags(self):
        ConductRecord.objects.create(
            venue=self.venue, phone=self.player.phone, severity=Severity.FLAG,
            note="Argued with the ref.",
        )
        records = flags_for(self.player.phone, self.venue)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["scope"], "venue")

    def test_a_platform_record_is_visible_at_a_venue(self):
        # A venue should know why a number is blocked, even when it was not them.
        self.ban(venue=None)
        records = flags_for(self.player.phone, self.venue)
        self.assertEqual(records[0]["scope"], "platform")

    def test_another_venues_record_is_not_visible(self):
        ConductRecord.objects.create(
            venue=self.other_venue, phone=self.player.phone, severity=Severity.FLAG
        )
        self.assertEqual(flags_for(self.player.phone, self.venue), [])


class NoShowTests(ConductBase):
    def mark_no_shows(self, count, user=None):
        for i in range(count):
            booking = self.book(user=user, days=2 + i, hour=19)
            booking.status = BookingStatus.NO_SHOW
            booking.save(update_fields=["status"])

    def test_repeat_no_shows_are_surfaced_with_evidence(self):
        self.mark_no_shows(3)
        rows = no_show_counts(self.venue)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["no_shows"], 3)
        self.assertEqual(rows[0]["phone"], self.player.phone)

    def test_below_the_threshold_nobody_is_named(self):
        self.mark_no_shows(2)
        self.assertEqual(no_show_counts(self.venue), [])

    def test_an_already_flagged_number_is_marked_as_such(self):
        self.mark_no_shows(3)
        ConductRecord.objects.create(
            venue=self.venue, phone=self.player.phone, severity=Severity.FLAG
        )
        self.assertTrue(no_show_counts(self.venue)[0]["already_flagged"])


class ConductApiTests(ConductBase):
    def url(self, path=""):
        return f"/api/admin/venues/{self.venue.pk}/conduct/{path}"

    def test_an_owner_can_flag_a_number(self):
        r = self.client_for(self.owner).post(
            self.url(),
            {"phone": "9802400001", "severity": "flag", "reason": "behaviour",
             "note": "Argued with the ref."},
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["scope"], "venue")

    def test_a_venue_cannot_plant_a_record_on_another_venue(self):
        r = self.client_for(self.owner).post(
            self.url(),
            {"phone": "9802400001", "severity": "ban", "venue": self.other_venue.pk},
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["venue"], self.venue.pk)

    def test_counter_staff_cannot_ban_anyone(self):
        r = self.client_for(self.staff).get(self.url())
        self.assertEqual(r.status_code, 403)

    def test_staff_can_still_check_a_number_before_a_walk_in(self):
        ConductRecord.objects.create(
            venue=self.venue, phone=self.player.phone, severity=Severity.FLAG
        )
        r = self.client_for(self.staff).get(
            f"/api/admin/venues/{self.venue.pk}/conduct-check/?phone=9802400001"
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(len(r.data["records"]), 1)
        self.assertFalse(r.data["blocked"])

    def test_the_check_reports_a_ban(self):
        self.ban(venue=self.venue)
        r = self.client_for(self.staff).get(
            f"/api/admin/venues/{self.venue.pk}/conduct-check/?phone=9802400001"
        )
        self.assertTrue(r.data["blocked"])

    def test_a_junk_number_checks_clean(self):
        r = self.client_for(self.staff).get(
            f"/api/admin/venues/{self.venue.pk}/conduct-check/?phone=banana"
        )
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.data["blocked"])

    def test_a_venue_can_lift_its_own_record(self):
        record = self.ban(venue=self.venue)
        r = self.client_for(self.owner).post(self.url(f"{record.pk}/lift/"))
        self.assertEqual(r.status_code, 200, r.data)
        self.assertFalse(r.data["is_active"])

    def test_a_venue_cannot_lift_a_platform_ban(self):
        record = self.ban(venue=None)
        r = self.client_for(self.owner).post(self.url(f"{record.pk}/lift/"))
        self.assertEqual(r.status_code, 403)

    def test_the_no_show_list_is_served(self):
        for i in range(3):
            booking = self.book(days=2 + i)
            booking.status = BookingStatus.NO_SHOW
            booking.save(update_fields=["status"])

        r = self.client_for(self.owner).get(self.url("no-shows/"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data[0]["no_shows"], 3)

    def test_a_ban_in_the_past_is_refused(self):
        r = self.client_for(self.owner).post(
            self.url(),
            {
                "phone": "9802400001",
                "severity": "ban",
                "expires_at": (timezone.now() - timedelta(days=1)).isoformat(),
            },
            format="json",
        )
        self.assertEqual(r.status_code, 400)


class PlatformConductTests(ConductBase):
    def test_an_operator_can_ban_across_the_platform(self):
        r = self.client_for(self.boss).post(
            "/api/platform/conduct/",
            {"phone": "9802400001", "severity": "ban", "reason": "damage"},
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["scope"], "platform")

        with self.assertRaises(Blacklisted):
            self.book()

    def test_platform_actions_are_audited(self):
        from apps.platformops.models import AuditEvent

        self.client_for(self.boss).post(
            "/api/platform/conduct/",
            {"phone": "9802400001", "severity": "ban"},
            format="json",
        )
        self.assertTrue(AuditEvent.objects.filter(action="conduct.create").exists())

    def test_an_operator_sees_every_venues_records(self):
        self.ban(venue=self.venue)
        self.ban(venue=self.other_venue, phone="+9779800000001")
        r = self.client_for(self.boss).get("/api/platform/conduct/")
        self.assertEqual(len(r.data), 2)

    def test_platform_scope_can_be_filtered(self):
        self.ban(venue=self.venue)
        self.ban(venue=None, phone="+9779800000002")
        r = self.client_for(self.boss).get("/api/platform/conduct/?scope=platform")
        self.assertEqual(len(r.data), 1)

    def test_a_player_cannot_reach_it(self):
        r = self.client_for(self.player).get("/api/platform/conduct/")
        self.assertEqual(r.status_code, 403)
