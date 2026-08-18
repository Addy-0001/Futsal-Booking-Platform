from datetime import datetime, time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Membership, PlatformRole, User, VenueRole
from apps.accounts.serializers import issue_tokens
from apps.addons.models import AddOn
from apps.addons.services import set_order
from apps.bookings.models import Source, Status as BookingStatus
from apps.bookings.services import create_booking
from apps.pricing.models import PriceRule
from apps.pricing.payments import Method, Payment
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .services import (
    court_usage,
    headline,
    loyal_players,
    peak_times,
    platform_overview,
    revenue_trend,
)

PW = "correct-horse-9"


class AnalyticsBase(TestCase):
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
        self.court_b = Court.objects.create(venue=self.venue, sport=self.sport, name="Pitch B")
        PriceRule.objects.create(venue=self.venue, kind="base", amount=Decimal("1000"))

        self.regular = User.objects.create_user(
            phone="9802400001", password=PW, full_name="Sabin Gurung"
        )
        self.casual = User.objects.create_user(phone="9802400002", password=PW)
        self.owner = User.objects.create_user(phone="9861300001", password=PW)
        self.outsider = User.objects.create_user(phone="9741500001", password=PW)
        Membership.objects.create(user=self.owner, venue=self.venue, role=VenueRole.OWNER)

    def client_for(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return c

    # A sentinel, so `user=None` means a walk-in rather than "use the default".
    DEFAULT = object()

    def past(self, days_ago, hour=19, user=DEFAULT, court=None, **kw):
        tz = timezone.get_current_timezone()
        day = (timezone.localtime(timezone.now()) - timedelta(days=days_ago)).date()
        start = timezone.make_aware(datetime.combine(day, time(hour)), tz)
        return create_booking(
            court or self.court,
            start,
            start + timedelta(hours=1),
            user=self.regular if user is self.DEFAULT else user,
            allow_past=True,
            **kw,
        )


class HeadlineTests(AnalyticsBase):
    def test_played_games_are_counted_and_valued(self):
        self.past(2)
        self.past(3)
        stats = headline(self.venue)
        self.assertEqual(stats["bookings"], 2)
        self.assertEqual(stats["court_value"], Decimal("2000.00"))

    def test_extras_land_in_the_booked_value(self):
        booking = self.past(2)
        water = AddOn.objects.create(venue=self.venue, name="Water", price=Decimal("50"))
        set_order(booking, [{"addon": water.id, "quantity": 4}], allow_past=True)

        stats = headline(self.venue)
        self.assertEqual(stats["addons_value"], Decimal("200.00"))
        self.assertEqual(stats["booked_value"], Decimal("1200.00"))

    def test_a_cancelled_game_leaves_the_value_and_lands_in_the_rate(self):
        self.past(2)
        self.past(3).cancel()

        stats = headline(self.venue)
        self.assertEqual(stats["bookings"], 1)
        self.assertEqual(stats["cancelled"], 1)
        self.assertEqual(stats["cancellation_rate"], 50.0)
        self.assertEqual(stats["court_value"], Decimal("1000.00"))

    def test_outstanding_is_what_is_still_owed(self):
        booking = self.past(2)
        Payment.objects.create(booking=booking, amount=Decimal("400"), method=Method.CASH)

        stats = headline(self.venue)
        self.assertEqual(stats["collected"], Decimal("400.00"))
        self.assertEqual(stats["outstanding"], Decimal("600.00"))

    def test_online_share_shows_what_the_platform_sent(self):
        self.past(2)
        self.past(3, source=Source.COUNTER, user=None, guest_name="Walk-in")

        self.assertEqual(headline(self.venue)["online_share"], 50.0)

    def test_a_quiet_venue_reports_zeroes_not_errors(self):
        stats = headline(self.venue)
        self.assertEqual(stats["bookings"], 0)
        self.assertEqual(stats["cancellation_rate"], 0)
        self.assertEqual(stats["online_share"], 0)

    def test_games_outside_the_window_are_not_counted(self):
        self.past(200)
        self.assertEqual(headline(self.venue, days=30)["bookings"], 0)

    def test_no_shows_are_counted_separately(self):
        booking = self.past(2)
        booking.status = BookingStatus.NO_SHOW
        booking.save(update_fields=["status"])

        stats = headline(self.venue)
        self.assertEqual(stats["no_shows"], 1)
        # A no-show still held the pitch, so it is not a cancellation.
        self.assertEqual(stats["cancelled"], 0)


class PeakTests(AnalyticsBase):
    def test_the_busiest_slot_is_named(self):
        # Three games at 19:00 seven days apart: same weekday, same hour.
        for weeks in range(3):
            self.past(7 * weeks + 7, hour=19)
        self.past(3, hour=8)

        peak = peak_times(self.venue)
        self.assertEqual(peak["busiest"]["bookings"], 3)
        self.assertEqual(peak["busiest"]["hour"], 19)

    def test_the_grid_covers_every_weekday(self):
        self.past(2)
        self.assertEqual(len(peak_times(self.venue)["rows"]), 7)

    def test_a_quiet_venue_has_no_peak(self):
        peak = peak_times(self.venue)
        self.assertIsNone(peak["busiest"])
        self.assertEqual(peak["hours"], [])


class TrendAndPlayerTests(AnalyticsBase):
    def test_the_trend_has_one_bucket_a_week(self):
        self.assertEqual(len(revenue_trend(self.venue, weeks=12)), 12)

    def test_the_trend_runs_oldest_first(self):
        trend = revenue_trend(self.venue, weeks=4)
        self.assertLess(trend[0]["week_of"], trend[-1]["week_of"])

    def test_a_recent_game_lands_in_the_last_bucket(self):
        self.past(1)
        trend = revenue_trend(self.venue, weeks=4)
        self.assertEqual(sum(b["bookings"] for b in trend), 1)

    def test_loyal_players_are_ranked_by_visits(self):
        for days in (5, 12, 19):
            self.past(days, user=self.regular)
        self.past(6, user=self.casual)

        loyal = loyal_players(self.venue)
        self.assertEqual(loyal[0]["name"], "Sabin Gurung")
        self.assertEqual(loyal[0]["bookings"], 3)
        self.assertEqual(loyal[0]["spend"], Decimal("3000.00"))

    def test_walk_ins_are_left_out_of_the_loyal_list(self):
        self.past(4, user=None, guest_name="Walk-in", source=Source.COUNTER)
        self.assertEqual(loyal_players(self.venue), [])

    def test_courts_are_ranked_by_use(self):
        self.past(2, court=self.court)
        self.past(3, court=self.court)
        self.past(4, court=self.court_b)

        usage = court_usage(self.venue)
        self.assertEqual(usage[0]["name"], "Pitch A")
        self.assertEqual(usage[0]["bookings"], 2)


class AnalyticsApiTests(AnalyticsBase):
    def url(self):
        return f"/api/admin/venues/{self.venue.pk}/analytics/"

    def test_the_owner_gets_the_dashboard(self):
        self.past(2)
        r = self.client_for(self.owner).get(self.url())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["headline"]["bookings"], 1)
        self.assertIn("peak", r.data)
        self.assertIn("trend", r.data)
        self.assertIn("loyal", r.data)

    def test_it_needs_the_analytics_permission(self):
        staff = User.objects.create_user(phone="9861300002", password=PW)
        Membership.objects.create(user=staff, venue=self.venue, role=VenueRole.STAFF)
        r = self.client_for(staff).get(self.url())
        self.assertEqual(r.status_code, 403)

    def test_an_outsider_gets_nothing(self):
        r = self.client_for(self.outsider).get(self.url())
        self.assertEqual(r.status_code, 403)

    def test_the_window_is_clamped(self):
        # An unbounded window would let anyone scan the whole table.
        r = self.client_for(self.owner).get(f"{self.url()}?days=99999")
        self.assertEqual(r.data["headline"]["days"], 365)

    def test_a_nonsense_window_falls_back(self):
        r = self.client_for(self.owner).get(f"{self.url()}?days=banana")
        self.assertEqual(r.data["headline"]["days"], 30)

    def test_the_platform_sees_every_venue(self):
        Venue.objects.create(name="Prime Futsal")
        boss = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )
        r = self.client_for(boss).get("/api/platform/analytics/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data["venues"]), 2)

    def test_a_player_cannot_reach_the_platform_view(self):
        r = self.client_for(self.regular).get("/api/platform/analytics/")
        self.assertEqual(r.status_code, 403)

    def test_platform_overview_carries_the_headline_numbers(self):
        self.past(2)
        rows = platform_overview()
        self.assertEqual(rows[0]["bookings"], 1)
        self.assertEqual(rows[0]["booked_value"], Decimal("1000.00"))
