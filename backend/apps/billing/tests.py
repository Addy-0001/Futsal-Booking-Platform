from datetime import datetime, time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Membership, PlatformRole, User, VenueRole
from apps.accounts.serializers import issue_tokens
from apps.bookings.models import Source
from apps.bookings.services import create_booking
from apps.pricing.models import PriceRule
from apps.venues.models import Court, OpeningHours, Sport, Venue

from .models import CommissionEntry, EntryReason, Settlement, SettlementStatus
from .services import commission_for, outstanding_for

PW = "correct-horse-9"


def at(d, hour):
    return timezone.make_aware(
        datetime.combine(d, time(hour)), timezone.get_current_timezone()
    )


class BillingBase(TestCase):
    def setUp(self):
        self.sport = Sport.objects.create(name="Futsal", default_slot_minutes=60)
        self.venue = Venue.objects.create(
            name="Bhaktapur Futsal", commission_percent=Decimal("10")
        )
        for wd in range(7):
            OpeningHours.objects.create(
                venue=self.venue, weekday=wd, opens_at=time(6), closes_at=time(22)
            )
        self.court = Court.objects.create(venue=self.venue, sport=self.sport, name="Full Pitch")
        PriceRule.objects.create(venue=self.venue, name="Flat", amount=Decimal("1000"))

        self.admin = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )
        self.owner = User.objects.create_user(phone="9861300001", password=PW)
        self.manager = User.objects.create_user(phone="9861300003", password=PW)
        self.player = User.objects.create_user(phone="9802400001", password=PW)
        Membership.objects.create(user=self.owner, venue=self.venue, role=VenueRole.OWNER)
        Membership.objects.create(user=self.manager, venue=self.venue, role=VenueRole.MANAGER)

        self.day = (timezone.localtime(timezone.now()) + timedelta(days=2)).date()

    def client_for(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return c

    def book(self, hour=13, source=Source.ONLINE):
        return create_booking(
            self.court, at(self.day, hour), at(self.day, hour + 1),
            user=self.player, source=source,
        )


class CommissionRuleTests(BillingBase):
    """The rule from the brief, stated directly."""

    def test_online_booking_earns_commission(self):
        booking = self.book(source=Source.ONLINE)
        entry = CommissionEntry.objects.get(booking=booking)
        self.assertEqual(entry.amount, Decimal("100.00"))
        self.assertEqual(entry.rate_percent, Decimal("10.00"))
        self.assertEqual(entry.basis_amount, Decimal("1000.00"))

    def test_counter_booking_earns_nothing(self):
        """A booking taken at the venue is the venue's own trade."""
        booking = self.book(source=Source.COUNTER)
        self.assertFalse(CommissionEntry.objects.filter(booking=booking).exists())

    def test_rate_is_per_venue_and_negotiable(self):
        self.venue.commission_percent = Decimal("7.5")
        self.venue.save()
        booking = self.book()
        self.assertEqual(CommissionEntry.objects.get(booking=booking).amount, Decimal("75.00"))

    def test_zero_rate_earns_nothing(self):
        self.venue.commission_percent = Decimal("0")
        self.venue.save()
        booking = self.book()
        self.assertFalse(CommissionEntry.objects.filter(booking=booking).exists())

    def test_unpriced_booking_earns_nothing(self):
        PriceRule.objects.all().delete()
        booking = self.book()
        self.assertIsNone(booking.price)
        self.assertFalse(CommissionEntry.objects.filter(booking=booking).exists())

    def test_rate_is_snapshotted_so_renegotiating_never_rewrites_history(self):
        booking = self.book()
        self.venue.commission_percent = Decimal("25")
        self.venue.save()

        entry = CommissionEntry.objects.get(booking=booking)
        self.assertEqual(entry.rate_percent, Decimal("10.00"))
        self.assertEqual(entry.amount, Decimal("100.00"))

    def test_commission_for_helper_matches_the_entry(self):
        booking = self.book()
        amount, rate = commission_for(booking)
        self.assertEqual(amount, Decimal("100.00"))
        self.assertEqual(rate, Decimal("10.00"))

    def test_a_booking_is_only_charged_once(self):
        from .services import record_booking_commission

        booking = self.book()
        record_booking_commission(booking)
        record_booking_commission(booking)
        self.assertEqual(
            CommissionEntry.objects.filter(booking=booking, reason=EntryReason.BOOKING).count(),
            1,
        )


class ReversalTests(BillingBase):
    def test_cancelling_credits_the_commission_back(self):
        booking = self.book()
        self.assertEqual(outstanding_for(self.venue), Decimal("100.00"))

        booking.cancel()
        self.assertEqual(outstanding_for(self.venue), Decimal("0.00"))

    def test_reversal_is_a_new_row_not_a_deletion(self):
        booking = self.book()
        booking.cancel()

        entries = CommissionEntry.objects.filter(booking=booking).order_by("reason")
        self.assertEqual([e.reason for e in entries], ["booking", "reversal"])
        self.assertEqual(entries[1].amount, Decimal("-100.00"))

    def test_cancelling_twice_reverses_once(self):
        booking = self.book()
        booking.cancel()
        booking.cancel()
        self.assertEqual(
            CommissionEntry.objects.filter(reason=EntryReason.REVERSAL).count(), 1
        )

    def test_cancelling_a_counter_booking_reverses_nothing(self):
        booking = self.book(source=Source.COUNTER)
        booking.cancel()
        self.assertEqual(CommissionEntry.objects.count(), 0)

    def test_cancelling_through_the_api_also_reverses(self):
        booking = self.book()
        self.client_for(self.player).post(f"/api/bookings/{booking.pk}/cancel/")
        self.assertEqual(outstanding_for(self.venue), Decimal("0.00"))


class SettlementTests(BillingBase):
    def setUp(self):
        super().setUp()
        self.book(13)
        self.book(15)

    def create_settlement(self):
        today = timezone.localtime(timezone.now()).date()
        return self.client_for(self.admin).post(
            "/api/platform/settlements/",
            {
                "venue": self.venue.pk,
                "period_start": str(today - timedelta(days=30)),
                "period_end": str(today),
            },
            format="json",
        )

    def test_creating_a_settlement_claims_the_unsettled_entries(self):
        r = self.create_settlement()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Decimal(r.data["total"]), Decimal("200.00"))
        self.assertEqual(outstanding_for(self.venue), Decimal("0.00"))

    def test_a_second_settlement_does_not_re_claim_the_same_entries(self):
        self.create_settlement()
        second = self.create_settlement()
        self.assertEqual(Decimal(second.data["total"]), Decimal("0.00"))

    def test_new_bookings_after_invoicing_start_a_fresh_balance(self):
        self.create_settlement()
        self.book(17)
        self.assertEqual(outstanding_for(self.venue), Decimal("100.00"))

    def test_issue_then_mark_paid(self):
        settlement_id = self.create_settlement().data["id"]
        c = self.client_for(self.admin)

        issued = c.post(f"/api/platform/settlements/{settlement_id}/issue/")
        self.assertEqual(issued.data["status"], SettlementStatus.ISSUED)

        paid = c.post(
            f"/api/platform/settlements/{settlement_id}/mark-paid/",
            {"reference": "NIC-8841"},
            format="json",
        )
        self.assertEqual(paid.data["status"], SettlementStatus.PAID)
        self.assertEqual(paid.data["reference"], "NIC-8841")

    def test_voiding_releases_the_entries(self):
        settlement_id = self.create_settlement().data["id"]
        self.client_for(self.admin).post(f"/api/platform/settlements/{settlement_id}/void/")

        self.assertEqual(outstanding_for(self.venue), Decimal("200.00"))
        self.assertEqual(
            Settlement.objects.get(pk=settlement_id).status, SettlementStatus.VOID
        )

    def test_total_is_never_typed_by_hand(self):
        r = self.client_for(self.admin).post(
            "/api/platform/settlements/",
            {
                "venue": self.venue.pk,
                "period_start": "2000-01-01",
                "period_end": "2000-01-31",
                "total": "999999",
            },
            format="json",
        )
        # Nothing falls in that period, so the total is zero regardless.
        self.assertEqual(Decimal(r.data["total"]), Decimal("0.00"))


class AdjustmentTests(BillingBase):
    def test_manual_credit(self):
        self.book()
        r = self.client_for(self.admin).post(
            "/api/platform/commission/",
            {"venue": self.venue.pk, "amount": "-50", "note": "Goodwill, outage"},
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["reason"], EntryReason.ADJUSTMENT)
        self.assertEqual(outstanding_for(self.venue), Decimal("50.00"))

    def test_adjustments_never_attach_to_a_booking(self):
        booking = self.book()
        self.client_for(self.admin).post(
            "/api/platform/commission/",
            {"venue": self.venue.pk, "amount": "-50", "booking": booking.pk},
            format="json",
        )
        adjustment = CommissionEntry.objects.get(reason=EntryReason.ADJUSTMENT)
        self.assertIsNone(adjustment.booking_id)

    def test_ledger_cannot_be_edited_or_deleted(self):
        self.book()
        entry = CommissionEntry.objects.first()
        c = self.client_for(self.admin)
        self.assertEqual(c.delete(f"/api/platform/commission/{entry.pk}/").status_code, 405)
        self.assertEqual(
            c.patch(
                f"/api/platform/commission/{entry.pk}/", {"amount": "0"}, format="json"
            ).status_code,
            405,
        )


class PayablesTests(BillingBase):
    def test_payables_show_earned_invoiced_and_outstanding(self):
        self.book(13)
        r = self.client_for(self.admin).get("/api/platform/payables/")
        row = next(x for x in r.data if x["venue"] == self.venue.pk)

        self.assertEqual(Decimal(row["earned"]), Decimal("100.00"))
        self.assertEqual(Decimal(row["unsettled"]), Decimal("100.00"))
        self.assertEqual(Decimal(row["invoiced"]), Decimal("0.00"))

    def test_summary_splits_online_from_counter(self):
        self.book(13, Source.ONLINE)
        self.book(15, Source.COUNTER)

        r = self.client_for(self.admin).get("/api/platform/commission-summary/")
        self.assertEqual(r.data["online"]["bookings"], 1)
        self.assertEqual(r.data["counter"]["bookings"], 1)
        self.assertEqual(Decimal(r.data["online"]["value"]), Decimal("1000.00"))
        # Counter trade is worth the same, and earns nothing.
        self.assertEqual(Decimal(r.data["counter"]["value"]), Decimal("1000.00"))
        self.assertEqual(Decimal(r.data["commission_earned"]), Decimal("100.00"))

    def test_summary_without_a_range_covers_everything(self):
        """An absent range means all time, not just today."""
        self.book(13)
        r = self.client_for(self.admin).get("/api/platform/commission-summary/")
        self.assertEqual(r.data["online"]["bookings"], 1)

    def test_summary_respects_an_explicit_range(self):
        self.book(13)
        long_ago = "2001-01-01"
        r = self.client_for(self.admin).get(
            f"/api/platform/commission-summary/?from={long_ago}&to={long_ago}"
        )
        self.assertEqual(r.data["online"]["bookings"], 0)

    def test_summary_rejects_a_bad_date(self):
        r = self.client_for(self.admin).get("/api/platform/commission-summary/?from=soon")
        self.assertEqual(r.status_code, 400)

    def test_rate_preview_before_renegotiating(self):
        self.book(13)
        r = self.client_for(self.admin).get(
            f"/api/platform/venues/{self.venue.pk}/commission-preview/?rate=15"
        )
        self.assertEqual(Decimal(r.data["current_commission"]), Decimal("100.00"))
        self.assertEqual(Decimal(r.data["preview_commission"]), Decimal("150.00"))

    def test_platform_billing_is_closed_to_venue_staff(self):
        c = self.client_for(self.owner)
        for path in ("payables", "commission", "settlements", "commission-summary"):
            self.assertEqual(c.get(f"/api/platform/{path}/").status_code, 403, path)


class VenueStatementTests(BillingBase):
    def url(self):
        return f"/api/admin/venues/{self.venue.pk}/statement/"

    def test_owner_sees_what_they_owe(self):
        self.book()
        r = self.client_for(self.owner).get(self.url())
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(Decimal(r.data["outstanding"]), Decimal("100.00"))
        self.assertEqual(Decimal(r.data["commission_percent"]), Decimal("10.00"))
        self.assertEqual(len(r.data["recent_entries"]), 1)

    def test_manager_cannot_see_it(self):
        """Payout visibility is the one thing a manager does not get."""
        self.assertEqual(self.client_for(self.manager).get(self.url()).status_code, 403)

    def test_players_cannot_see_it(self):
        self.assertEqual(self.client_for(self.player).get(self.url()).status_code, 403)

    def test_draft_settlements_are_hidden_from_the_venue(self):
        self.book()
        today = timezone.localtime(timezone.now()).date()
        self.client_for(self.admin).post(
            "/api/platform/settlements/",
            {
                "venue": self.venue.pk,
                "period_start": str(today - timedelta(days=30)),
                "period_end": str(today),
            },
            format="json",
        )
        r = self.client_for(self.owner).get(self.url())
        self.assertEqual(r.data["settlements"], [])
