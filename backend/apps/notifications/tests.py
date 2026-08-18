from datetime import datetime, time, timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Membership, PlatformRole, User, VenueRole
from apps.accounts.serializers import issue_tokens
from apps.bookings.services import create_booking
from apps.pricing.models import PriceRule
from apps.pricing.payments import Payment
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .backends.locmem import outbox
from .models import Event, Notification, PhoneVerification, Status, Template
from .services import ensure_templates, request_otp, verify_otp
from .tasks import send_due_notifications, send_notification

PW = "correct-horse-9"
LOCMEM = "apps.notifications.backends.locmem.LocMemBackend"


def at(d, hour):
    return timezone.make_aware(
        datetime.combine(d, time(hour)), timezone.get_current_timezone()
    )


@override_settings(SMS_BACKEND=LOCMEM)
class NotifyBase(TestCase):
    def setUp(self):
        outbox.clear()
        ensure_templates()

        self.sport = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(name="Bhaktapur Futsal", reminder_hours=3)
        for wd in range(7):
            OpeningHours.objects.create(
                venue=self.venue, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        self.court = Court.objects.create(venue=self.venue, sport=self.sport, name="Full Pitch")
        PriceRule.objects.create(venue=self.venue, name="Flat", amount=Decimal("1000"))

        self.player = User.objects.create_user(
            phone="9802400001", password=PW, full_name="Sabin Gurung"
        )
        self.admin = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )
        self.owner = User.objects.create_user(phone="9861300001", password=PW)
        Membership.objects.create(user=self.owner, venue=self.venue, role=VenueRole.OWNER)

        self.day = (timezone.localtime(timezone.now()) + timedelta(days=2)).date()

    def client_for(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return c

    def book(self, hour=13, **kw):
        return create_booking(
            self.court, at(self.day, hour), at(self.day, hour + 1), user=self.player, **kw
        )


class TemplateTests(NotifyBase):
    def test_defaults_cover_every_event(self):
        self.assertEqual(Template.objects.count(), len(Event.choices))

    def test_seeding_never_overwrites_an_edit(self):
        template = Template.objects.get(event=Event.BOOKING_CONFIRMED)
        template.body = "Custom wording"
        template.save()

        ensure_templates()
        template.refresh_from_db()
        self.assertEqual(template.body, "Custom wording")

    def test_placeholders_are_filled(self):
        self.book()
        message = Notification.objects.get(event=Event.BOOKING_CONFIRMED)
        self.assertIn("Bhaktapur Futsal", message.body)
        self.assertIn("Full Pitch", message.body)
        self.assertNotIn("{venue}", message.body)

    def test_unknown_placeholder_is_left_visible_rather_than_crashing(self):
        Template.objects.filter(event=Event.BOOKING_CONFIRMED).update(
            body="Hello {nonsense}, see you at {venue}."
        )
        self.book()
        body = Notification.objects.get(event=Event.BOOKING_CONFIRMED).body
        self.assertIn("{nonsense}", body)
        self.assertIn("Bhaktapur Futsal", body)

    def test_deactivating_a_template_stops_that_message(self):
        Template.objects.filter(event=Event.BOOKING_CONFIRMED).update(is_active=False)
        self.book()
        self.assertFalse(
            Notification.objects.filter(event=Event.BOOKING_CONFIRMED).exists()
        )


class BookingNotificationTests(NotifyBase):
    def test_booking_sends_a_confirmation_now(self):
        self.book()
        message = Notification.objects.get(event=Event.BOOKING_CONFIRMED)
        self.assertEqual(message.status, Status.SENT)
        self.assertEqual(len(outbox), 1)
        self.assertEqual(outbox[0]["phone"], self.player.phone)

    def test_reminder_is_scheduled_not_sent(self):
        booking = self.book()
        reminder = Notification.objects.get(event=Event.BOOKING_REMINDER)
        self.assertEqual(reminder.status, Status.PENDING)
        self.assertEqual(reminder.scheduled_for, booking.start_at - timedelta(hours=3))
        # Only the confirmation actually went out.
        self.assertEqual(len(outbox), 1)

    def test_reminder_is_skipped_when_the_game_is_too_soon(self):
        """A booking made inside the reminder window would text about the past."""
        soon = timezone.localtime(timezone.now()) + timedelta(hours=1)
        # Open all day so the late booking is allowed.
        OpeningHours.objects.filter(venue=self.venue).update(
            opens_at=time(0), closes_at=time(23)
        )
        create_booking(
            self.court,
            soon.replace(minute=0, second=0, microsecond=0),
            soon.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1),
            user=self.player,
        )
        self.assertFalse(Notification.objects.filter(event=Event.BOOKING_REMINDER).exists())

    def test_zero_reminder_hours_disables_reminders(self):
        self.venue.reminder_hours = 0
        self.venue.save()
        self.book()
        self.assertFalse(Notification.objects.filter(event=Event.BOOKING_REMINDER).exists())

    def test_cancelling_notifies_and_kills_the_pending_reminder(self):
        booking = self.book()
        booking.cancel()

        self.assertEqual(
            Notification.objects.get(event=Event.BOOKING_REMINDER).status, Status.CANCELLED
        )
        self.assertEqual(
            Notification.objects.get(event=Event.BOOKING_CANCELLED).status, Status.SENT
        )

    def test_walk_in_with_a_phone_is_texted(self):
        create_booking(
            self.court,
            at(self.day, 15),
            at(self.day, 16),
            guest_name="Bibek Thapa",
            guest_phone="+9779741500001",
        )
        message = Notification.objects.get(event=Event.BOOKING_CONFIRMED)
        self.assertEqual(message.to_phone, "+9779741500001")

    def test_walk_in_without_a_phone_sends_nothing(self):
        create_booking(
            self.court, at(self.day, 15), at(self.day, 16), guest_name="No Number"
        )
        self.assertEqual(Notification.objects.count(), 0)

    def test_venue_can_turn_notifications_off_entirely(self):
        self.venue.notifications_enabled = False
        self.venue.save()
        self.book()
        self.assertEqual(Notification.objects.count(), 0)

    def test_staff_are_told_when_the_venue_opts_in(self):
        self.venue.notify_staff_on_booking = True
        self.venue.save()
        self.book()

        staff_message = Notification.objects.get(event=Event.BOOKING_NEW_FOR_VENUE)
        self.assertEqual(staff_message.to_phone, self.owner.phone)

    def test_staff_are_not_told_by_default(self):
        self.book()
        self.assertFalse(
            Notification.objects.filter(event=Event.BOOKING_NEW_FOR_VENUE).exists()
        )

    def test_payment_sends_a_receipt(self):
        booking = self.book()
        self.client_for(self.owner).post(
            f"/api/admin/venues/{self.venue.pk}/payments/",
            {"booking": booking.pk, "amount": "400"},
            format="json",
        )
        message = Notification.objects.get(event=Event.PAYMENT_RECEIVED)
        self.assertIn("400", message.body)
        self.assertIn("600", message.body)  # remaining balance


class DeliveryTests(NotifyBase):
    def test_sweeper_picks_up_a_due_reminder(self):
        self.book()
        reminder = Notification.objects.get(event=Event.BOOKING_REMINDER)

        # Nothing due yet.
        self.assertEqual(send_due_notifications(), 0)

        Notification.objects.filter(pk=reminder.pk).update(
            scheduled_for=timezone.now() - timedelta(minutes=1)
        )
        self.assertEqual(send_due_notifications(), 1)
        reminder.refresh_from_db()
        self.assertEqual(reminder.status, Status.SENT)

    def test_sweeper_ignores_a_cancelled_reminder(self):
        booking = self.book()
        booking.cancel()
        Notification.objects.filter(event=Event.BOOKING_REMINDER).update(
            scheduled_for=timezone.now() - timedelta(minutes=1)
        )
        self.assertEqual(send_due_notifications(), 0)

    @override_settings(SMS_BACKEND="apps.notifications.tests.FailingBackend")
    def test_a_failure_is_retried_then_marked_failed(self):
        message = Notification.objects.create(
            event=Event.BOOKING_CONFIRMED, to_phone="+9779802400001", body="hi"
        )
        for _ in range(3):
            send_notification(message.pk)

        message.refresh_from_db()
        self.assertEqual(message.status, Status.FAILED)
        self.assertEqual(message.attempts, 3)
        self.assertIn("gateway", message.error)

    def test_sending_twice_does_not_send_twice(self):
        self.book()
        message = Notification.objects.get(event=Event.BOOKING_CONFIRMED)
        send_notification(message.pk)
        self.assertEqual(len(outbox), 1)

    def test_operator_can_resend_a_failure(self):
        message = Notification.objects.create(
            event=Event.BOOKING_CONFIRMED,
            to_phone="+9779802400001",
            body="hi",
            status=Status.FAILED,
            attempts=3,
            error="gateway down",
        )
        r = self.client_for(self.admin).post(
            f"/api/platform/notifications/{message.pk}/resend/"
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["status"], Status.SENT)

    def test_resending_something_already_sent_is_refused(self):
        self.book()
        message = Notification.objects.get(event=Event.BOOKING_CONFIRMED)
        r = self.client_for(self.admin).post(
            f"/api/platform/notifications/{message.pk}/resend/"
        )
        self.assertEqual(r.status_code, 400)

    def test_the_log_is_platform_only(self):
        self.assertEqual(
            self.client_for(self.owner).get("/api/platform/notifications/").status_code, 403
        )


class OtpTests(NotifyBase):
    def latest_code(self):
        """Read the code out of the message, the way a person would."""
        body = outbox[-1]["body"]
        return "".join(c for c in body.split()[0] if c.isdigit())

    def test_request_then_verify(self):
        request_otp("+9779802400001")
        self.assertEqual(len(outbox), 1)

        ok, error = verify_otp("+9779802400001", self.latest_code())
        self.assertTrue(ok, error)
        self.player.refresh_from_db()
        self.assertTrue(self.player.phone_verified)

    def test_the_code_is_not_stored_in_the_clear(self):
        request_otp("+9779802400001")
        code = self.latest_code()
        record = PhoneVerification.objects.get()
        self.assertNotIn(code, record.code_hash)

    def test_a_wrong_code_is_refused(self):
        request_otp("+9779802400001")
        ok, error = verify_otp("+9779802400001", "000000")
        self.assertFalse(ok)
        self.assertIn("not right", error)

    def test_attempts_are_capped(self):
        request_otp("+9779802400001")
        for _ in range(5):
            verify_otp("+9779802400001", "000000")

        ok, error = verify_otp("+9779802400001", self.latest_code())
        self.assertFalse(ok)
        self.assertIn("Too many", error)

    def test_an_expired_code_is_refused(self):
        request_otp("+9779802400001")
        PhoneVerification.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        ok, error = verify_otp("+9779802400001", self.latest_code())
        self.assertFalse(ok)
        self.assertIn("expired", error)

    def test_resending_immediately_is_refused(self):
        request_otp("+9779802400001")
        _, error = request_otp("+9779802400001")
        self.assertIn("Wait a minute", error)

    def test_a_code_only_works_for_its_own_number(self):
        request_otp("+9779802400001")
        code = self.latest_code()
        ok, _ = verify_otp("+9779741500001", code)
        self.assertFalse(ok)

    def test_verifying_without_asking_is_refused(self):
        ok, error = verify_otp("+9779802400001", "123456")
        self.assertFalse(ok)
        self.assertIn("Ask for a code", error)


@override_settings(SMS_BACKEND=LOCMEM)
class OtpApiTests(TestCase):
    def setUp(self):
        outbox.clear()
        ensure_templates()
        self.user = User.objects.create_user(phone="9802400001", password=PW)

    def test_public_request_and_verify(self):
        c = APIClient()
        r = c.post("/api/auth/otp/request/", {"phone": "9802400001"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)

        code = "".join(ch for ch in outbox[-1]["body"].split()[0] if ch.isdigit())
        r = c.post(
            "/api/auth/otp/verify/", {"phone": "9802400001", "code": code}, format="json"
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.phone_verified)

    def test_a_landline_is_refused_before_anything_is_sent(self):
        r = APIClient().post(
            "/api/auth/otp/request/", {"phone": "+97714445555"}, format="json"
        )
        self.assertEqual(r.status_code, 400)
        self.assertEqual(len(outbox), 0)

    def test_a_wrong_code_returns_a_field_error(self):
        c = APIClient()
        c.post("/api/auth/otp/request/", {"phone": "9802400001"}, format="json")
        r = c.post(
            "/api/auth/otp/verify/", {"phone": "9802400001", "code": "000000"}, format="json"
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("code", r.data)


class FailingBackend:
    """Used by one test to prove retry and failure handling."""

    def send(self, phone, body):
        from .backends.base import SendResult

        return SendResult(False, error="gateway unreachable")
