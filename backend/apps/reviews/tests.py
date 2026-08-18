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

from .models import Review, ReviewStatus, reviewable_bookings, venue_rating

PW = "correct-horse-9"


class ReviewBase(TestCase):
    def setUp(self):
        self.sport = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(
            name="Bhaktapur Futsal", notifications_enabled=False
        )
        for wd in range(7):
            OpeningHours.objects.create(
                venue=self.venue, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        self.court = Court.objects.create(venue=self.venue, sport=self.sport, name="Full Pitch")
        PriceRule.objects.create(venue=self.venue, kind="base", amount=Decimal("1500"))

        self.player = User.objects.create_user(
            phone="9802400001", password=PW, full_name="Sabin Gurung"
        )
        self.other = User.objects.create_user(phone="9802400002", password=PW)
        self.owner = User.objects.create_user(phone="9861300001", password=PW)
        self.boss = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )
        Membership.objects.create(user=self.owner, venue=self.venue, role=VenueRole.OWNER)

    def client_for(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return c

    def played(self, user=None, days_ago=2):
        """A booking in the past, made the only way the engine allows."""
        tz = timezone.get_current_timezone()
        day = (timezone.localtime(timezone.now()) - timedelta(days=days_ago)).date()
        start = timezone.make_aware(datetime.combine(day, time(19)), tz)
        return create_booking(
            self.court, start, start + timedelta(hours=1), user=user or self.player,
            allow_past=True,
        )

    def upcoming(self):
        tz = timezone.get_current_timezone()
        day = (timezone.localtime(timezone.now()) + timedelta(days=3)).date()
        start = timezone.make_aware(datetime.combine(day, time(19)), tz)
        return create_booking(self.court, start, start + timedelta(hours=1), user=self.player)

    def review(self, booking=None, rating=5, **kw):
        booking = booking or self.played()
        return Review.objects.create(
            booking=booking,
            venue=self.venue,
            author=booking.user,
            rating=rating,
            **kw,
        )

    def post_review(self, booking, client=None, **body):
        return (client or self.client_for(self.player)).post(
            "/api/my-reviews/",
            {"booking": booking.id, "rating": 4, **body},
            format="json",
        )


class EarningTests(ReviewBase):
    def test_a_played_game_can_be_reviewed(self):
        r = self.post_review(self.played())
        self.assertEqual(r.status_code, 201, r.data)

    def test_a_game_not_yet_played_cannot(self):
        r = self.post_review(self.upcoming())
        self.assertEqual(r.status_code, 400)

    def test_somebody_elses_game_cannot(self):
        booking = self.played(user=self.other)
        r = self.post_review(booking)
        self.assertEqual(r.status_code, 400)

    def test_a_cancelled_game_cannot(self):
        booking = self.played()
        booking.status = BookingStatus.CANCELLED
        booking.save(update_fields=["status"])
        r = self.post_review(booking)
        self.assertEqual(r.status_code, 400)

    def test_the_same_game_cannot_be_reviewed_twice(self):
        booking = self.played()
        self.post_review(booking)
        r = self.post_review(booking)
        self.assertEqual(r.status_code, 400)

    def test_reviewing_requires_signing_in(self):
        r = APIClient().post("/api/my-reviews/", {}, format="json")
        self.assertEqual(r.status_code, 401)

    def test_pending_lists_games_worth_prompting_about(self):
        self.played()
        self.upcoming()
        r = self.client_for(self.player).get("/api/my-reviews/pending/")
        self.assertEqual(len(r.data), 1)

    def test_a_reviewed_game_drops_off_the_prompt_list(self):
        booking = self.played()
        self.post_review(booking)
        r = self.client_for(self.player).get("/api/my-reviews/pending/")
        self.assertEqual(r.data, [])

    def test_an_old_game_is_not_prompted_for(self):
        self.played(days_ago=60)
        self.assertEqual(reviewable_bookings(self.player).count(), 0)


class RatingTests(ReviewBase):
    def test_the_average_is_computed_from_published_reviews(self):
        self.review(rating=5)
        self.review(booking=self.played(user=self.other, days_ago=3), rating=3)

        stats = venue_rating(self.venue)
        self.assertEqual(stats["average"], 4.0)
        self.assertEqual(stats["count"], 2)

    def test_a_hidden_review_leaves_the_average(self):
        self.review(rating=5)
        bad = self.review(booking=self.played(user=self.other, days_ago=3), rating=1)
        bad.status = ReviewStatus.HIDDEN
        bad.save()

        stats = venue_rating(self.venue)
        self.assertEqual(stats["average"], 5.0)
        self.assertEqual(stats["count"], 1)

    def test_a_venue_with_no_reviews_has_no_average(self):
        stats = venue_rating(self.venue)
        self.assertIsNone(stats["average"])
        self.assertEqual(stats["count"], 0)

    def test_aspect_scores_average_separately(self):
        self.review(rating=5, lighting=2, court_quality=5)
        stats = venue_rating(self.venue)
        self.assertEqual(stats["lighting"], 2.0)
        self.assertEqual(stats["court_quality"], 5.0)

    def test_the_rating_rides_along_with_the_venue_list(self):
        self.review(rating=4)
        r = APIClient().get("/api/venues/")
        self.assertEqual(r.data[0]["rating"]["average"], 4.0)


class PublicTests(ReviewBase):
    def test_reviews_are_public(self):
        self.review(rating=5, comment="Great surface.")
        r = APIClient().get(f"/api/reviews/?venue={self.venue.slug}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data["reviews"]), 1)
        self.assertEqual(r.data["rating"]["average"], 5.0)

    def test_only_a_first_name_is_shown(self):
        self.review()
        r = APIClient().get(f"/api/reviews/?venue={self.venue.slug}")
        self.assertEqual(r.data["reviews"][0]["author_name"], "Sabin")

    def test_a_hidden_review_is_not_shown(self):
        review = self.review()
        review.status = ReviewStatus.HIDDEN
        review.save()
        r = APIClient().get(f"/api/reviews/?venue={self.venue.slug}")
        self.assertEqual(r.data["reviews"], [])

    def test_the_public_view_leaks_no_moderation_state(self):
        self.review()
        r = APIClient().get(f"/api/reviews/?venue={self.venue.slug}")
        self.assertNotIn("status", r.data["reviews"][0])
        self.assertNotIn("booking", r.data["reviews"][0])


class VenueReplyTests(ReviewBase):
    def test_a_venue_can_reply_once(self):
        review = self.review(rating=2, comment="Lights were out.")
        r = self.client_for(self.owner).post(
            f"/api/admin/venues/{self.venue.pk}/reviews/{review.pk}/reply/",
            {"reply": "Fixed the following week, sorry about that."},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertIsNotNone(r.data["replied_at"])

    def test_the_reply_shows_publicly(self):
        review = self.review()
        self.client_for(self.owner).post(
            f"/api/admin/venues/{self.venue.pk}/reviews/{review.pk}/reply/",
            {"reply": "Thanks!"},
            format="json",
        )
        r = APIClient().get(f"/api/reviews/?venue={self.venue.slug}")
        self.assertEqual(r.data["reviews"][0]["reply"], "Thanks!")

    def test_a_venue_cannot_hide_its_own_bad_review(self):
        # A venue that could bury criticism would make every good review
        # worthless, so hiding is the platform's power alone.
        review = self.review(rating=1)
        r = self.client_for(self.owner).post(f"/api/platform/reviews/{review.pk}/hide/")
        self.assertEqual(r.status_code, 403)

    def test_a_venue_cannot_delete_a_review(self):
        review = self.review(rating=1)
        r = self.client_for(self.owner).delete(
            f"/api/admin/venues/{self.venue.pk}/reviews/{review.pk}/"
        )
        self.assertIn(r.status_code, (403, 405))

    def test_an_outsider_cannot_read_the_moderation_view(self):
        r = self.client_for(self.other).get(f"/api/admin/venues/{self.venue.pk}/reviews/")
        self.assertEqual(r.status_code, 403)


class PlatformTests(ReviewBase):
    def test_an_operator_can_hide_and_republish(self):
        review = self.review(rating=1, comment="Abusive nonsense")
        c = self.client_for(self.boss)

        hidden = c.post(
            f"/api/platform/reviews/{review.pk}/hide/",
            {"reason": "Abusive language."},
            format="json",
        )
        self.assertEqual(hidden.data["status"], ReviewStatus.HIDDEN)

        back = c.post(f"/api/platform/reviews/{review.pk}/publish/")
        self.assertEqual(back.data["status"], ReviewStatus.PUBLISHED)

    def test_hiding_is_audited(self):
        from apps.platformops.models import AuditEvent

        review = self.review(rating=1)
        self.client_for(self.boss).post(f"/api/platform/reviews/{review.pk}/hide/")
        self.assertTrue(AuditEvent.objects.filter(action="review.hide").exists())

    def test_low_scores_can_be_filtered_for_attention(self):
        self.review(rating=1)
        self.review(booking=self.played(user=self.other, days_ago=3), rating=5)

        r = self.client_for(self.boss).get("/api/platform/reviews/?flagged=true")
        self.assertEqual(len(r.data), 1)

    def test_a_player_cannot_reach_moderation(self):
        r = self.client_for(self.player).get("/api/platform/reviews/")
        self.assertEqual(r.status_code, 403)
