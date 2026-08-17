from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Membership, PlatformRole, User, VenueRole
from apps.accounts.serializers import issue_tokens
from apps.venues.models import Venue

from .models import AuditEvent, Ticket, TicketMessage, TicketStatus

PW = "correct-horse-9"


class OpsBase(TestCase):
    def setUp(self):
        self.venue = Venue.objects.create(name="Bhaktapur Futsal", city="Bhaktapur")
        self.other_venue = Venue.objects.create(name="Prime Futsal", city="Lalitpur")

        self.admin = User.objects.create_user(
            phone="9801000001", password=PW, platform_role=PlatformRole.ADMIN
        )
        self.support = User.objects.create_user(
            phone="9801000002", password=PW, platform_role=PlatformRole.SUPPORT
        )
        self.owner = User.objects.create_user(
            phone="9861300001", password=PW, full_name="Pratik Suwal"
        )
        self.player = User.objects.create_user(phone="9802400001", password=PW)
        Membership.objects.create(user=self.owner, venue=self.venue, role=VenueRole.OWNER)

    def client_for(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
        return c


class PlatformUserTests(OpsBase):
    def test_admin_lists_and_searches_users(self):
        r = self.client_for(self.admin).get("/api/platform/users/?q=Pratik")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([u["phone"] for u in r.data], ["+9779861300001"])

    def test_admin_creates_a_user(self):
        r = self.client_for(self.admin).post(
            "/api/platform/users/",
            {"phone": "9841100001", "full_name": "Deepak Maharjan"},
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertTrue(User.objects.by_phone("9841100001").exists())

    def test_creating_a_user_is_audited(self):
        self.client_for(self.admin).post(
            "/api/platform/users/", {"phone": "9841100001"}, format="json"
        )
        event = AuditEvent.objects.get(action="user.create")
        self.assertEqual(event.actor, self.admin)
        self.assertIn("phone", event.after)

    def test_editing_a_user_records_only_what_changed(self):
        self.client_for(self.admin).patch(
            f"/api/platform/users/{self.owner.pk}/",
            {"full_name": "Pratik S. Suwal"},
            format="json",
        )
        event = AuditEvent.objects.get(action="user.update")
        self.assertEqual(list(event.after), ["full_name"])
        self.assertEqual(event.before["full_name"], "Pratik Suwal")
        self.assertEqual(event.after["full_name"], "Pratik S. Suwal")

    def test_delete_deactivates_rather_than_destroys(self):
        r = self.client_for(self.admin).delete(f"/api/platform/users/{self.player.pk}/")
        self.assertEqual(r.status_code, 204)
        self.player.refresh_from_db()
        self.assertFalse(self.player.is_active)
        self.assertTrue(User.objects.filter(pk=self.player.pk).exists())

    def test_password_reset_never_logs_the_password(self):
        r = self.client_for(self.admin).post(
            f"/api/platform/users/{self.owner.pk}/set-password/",
            {"password": "brand-new-secret-1"},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.check_password("brand-new-secret-1"))

        event = AuditEvent.objects.get(action="user.set_password")
        self.assertNotIn("brand-new-secret-1", str(event.before) + str(event.after))

    def test_short_password_rejected(self):
        r = self.client_for(self.admin).post(
            f"/api/platform/users/{self.owner.pk}/set-password/",
            {"password": "short"},
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_venue_owner_cannot_reach_platform_users(self):
        self.assertEqual(self.client_for(self.owner).get("/api/platform/users/").status_code, 403)


class PlatformVenueTests(OpsBase):
    def test_admin_creates_a_venue(self):
        r = self.client_for(self.admin).post(
            "/api/platform/venues-manage/",
            {"name": "New Ground Futsal", "city": "Pokhara"},
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["slug"], "new-ground-futsal")

    def test_delete_suspends_rather_than_destroys(self):
        self.client_for(self.admin).delete(f"/api/platform/venues-manage/{self.venue.pk}/")
        self.venue.refresh_from_db()
        self.assertFalse(self.venue.is_active)
        self.assertTrue(AuditEvent.objects.filter(action="venue.suspend").exists())

    def test_activate_brings_it_back(self):
        self.venue.is_active = False
        self.venue.save()
        r = self.client_for(self.admin).post(
            f"/api/platform/venues-manage/{self.venue.pk}/activate/"
        )
        self.assertEqual(r.status_code, 200)
        self.venue.refresh_from_db()
        self.assertTrue(self.venue.is_active)

    def test_assign_owner_creates_the_account_when_new(self):
        r = self.client_for(self.admin).post(
            f"/api/platform/venues-manage/{self.other_venue.pk}/assign-owner/",
            {"phone": "9851200001", "full_name": "Kiran Adhikari"},
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertTrue(r.data["created_account"])
        self.assertTrue(
            Membership.objects.filter(
                venue=self.other_venue, role=VenueRole.OWNER
            ).exists()
        )

    def test_assign_owner_reuses_an_existing_account(self):
        r = self.client_for(self.admin).post(
            f"/api/platform/venues-manage/{self.other_venue.pk}/assign-owner/",
            {"phone": "9802400001"},
            format="json",
        )
        self.assertFalse(r.data["created_account"])
        self.assertEqual(User.objects.by_phone("9802400001").count(), 1)


class ImpersonationTests(OpsBase):
    def test_admin_can_act_as_a_venue_owner(self):
        r = self.client_for(self.admin).post(
            "/api/platform/impersonate/",
            {"venue": self.venue.pk, "reason": "Owner cannot cancel a booking"},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["acting_as"]["phone"], self.owner.phone)
        self.assertNotIn("refresh", r.data)

    def test_impersonated_token_authenticates_as_the_target(self):
        token = self.client_for(self.admin).post(
            "/api/platform/impersonate/", {"venue": self.venue.pk}, format="json"
        ).data["access"]

        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        me = c.get("/api/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["phone"], self.owner.phone)

    def test_impersonated_session_cannot_reach_platform_endpoints(self):
        """Acting as an owner must not carry the operator's own powers."""
        token = self.client_for(self.admin).post(
            "/api/platform/impersonate/", {"venue": self.venue.pk}, format="json"
        ).data["access"]

        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(c.get("/api/platform/users/").status_code, 403)

    def test_actions_while_impersonating_name_the_real_operator(self):
        token = self.client_for(self.admin).post(
            "/api/platform/impersonate/", {"venue": self.venue.pk}, format="json"
        ).data["access"]

        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        c.post("/api/tickets/", {"subject": "Raised while impersonating"}, format="json")

        event = AuditEvent.objects.get(action="ticket.create")
        self.assertEqual(event.actor, self.owner)
        self.assertEqual(event.on_behalf_of, self.admin)

    def test_impersonation_is_audited_with_the_reason(self):
        self.client_for(self.admin).post(
            "/api/platform/impersonate/",
            {"venue": self.venue.pk, "reason": "Phone support"},
            format="json",
        )
        event = AuditEvent.objects.get(action="user.impersonate")
        self.assertEqual(event.actor, self.admin)
        self.assertIn("Phone support", event.summary)

    def test_cannot_impersonate_another_platform_admin(self):
        boss = User.objects.create_user(
            phone="9801000009", password=PW, platform_role=PlatformRole.ADMIN
        )
        r = self.client_for(self.admin).post(
            "/api/platform/impersonate/", {"user": boss.pk}, format="json"
        )
        self.assertEqual(r.status_code, 400)

    def test_venue_without_an_owner_is_refused(self):
        r = self.client_for(self.admin).post(
            "/api/platform/impersonate/", {"venue": self.other_venue.pk}, format="json"
        )
        self.assertEqual(r.status_code, 400)

    def test_owner_cannot_impersonate_anyone(self):
        r = self.client_for(self.owner).post(
            "/api/platform/impersonate/", {"user": self.player.pk}, format="json"
        )
        self.assertEqual(r.status_code, 403)

    def test_token_stops_working_if_the_operator_loses_platform_access(self):
        token = self.client_for(self.admin).post(
            "/api/platform/impersonate/", {"venue": self.venue.pk}, format="json"
        ).data["access"]

        self.admin.platform_role = PlatformRole.PLAYER
        self.admin.is_superuser = False
        self.admin.save()

        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(c.get("/api/auth/me/").status_code, 401)


class AuditLogTests(OpsBase):
    def test_log_is_read_only(self):
        c = self.client_for(self.admin)
        c.post("/api/platform/users/", {"phone": "9841100001"}, format="json")
        event = AuditEvent.objects.get()

        self.assertEqual(c.get("/api/platform/audit/").status_code, 200)
        self.assertEqual(c.delete(f"/api/platform/audit/{event.pk}/").status_code, 405)
        self.assertEqual(
            c.patch(f"/api/platform/audit/{event.pk}/", {"action": "x"}, format="json").status_code,
            405,
        )

    def test_changes_are_presented_as_field_diffs(self):
        c = self.client_for(self.admin)
        c.patch(
            f"/api/platform/users/{self.owner.pk}/", {"full_name": "Renamed"}, format="json"
        )
        r = c.get("/api/platform/audit/?action=user.update")
        self.assertEqual(
            r.data[0]["changes"],
            [{"field": "full_name", "from": "Pratik Suwal", "to": "Renamed"}],
        )

    def test_filtering_by_venue(self):
        c = self.client_for(self.admin)
        c.delete(f"/api/platform/venues-manage/{self.venue.pk}/")
        r = c.get(f"/api/platform/audit/?venue={self.venue.pk}")
        self.assertEqual(len(r.data), 1)
        self.assertEqual(r.data[0]["action"], "venue.suspend")

    def test_venue_staff_cannot_read_the_audit_log(self):
        self.assertEqual(self.client_for(self.owner).get("/api/platform/audit/").status_code, 403)


class TicketTests(OpsBase):
    def open_ticket(self, user, **kw):
        return self.client_for(user).post(
            "/api/tickets/",
            {"subject": "Court was double booked", "body": "It happened again.", **kw},
            format="json",
        )

    def test_player_opens_a_ticket(self):
        r = self.open_ticket(self.player)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Ticket.objects.get().opened_by, self.player)
        # The body becomes the first message rather than a separate field.
        self.assertEqual(TicketMessage.objects.count(), 1)

    def test_players_see_only_their_own_tickets(self):
        self.open_ticket(self.player)
        self.open_ticket(self.owner)
        r = self.client_for(self.player).get("/api/tickets/")
        self.assertEqual(len(r.data), 1)

    def test_support_sees_every_ticket(self):
        self.open_ticket(self.player)
        self.open_ticket(self.owner)
        r = self.client_for(self.support).get("/api/tickets/")
        self.assertEqual(len(r.data), 2)

    def test_internal_notes_are_hidden_from_the_reporter(self):
        ticket_id = self.open_ticket(self.player).data["id"]
        self.client_for(self.support).post(
            f"/api/tickets/{ticket_id}/reply/",
            {"body": "Refund this one, venue at fault", "is_internal": True},
            format="json",
        )

        reporter = self.client_for(self.player).get(f"/api/tickets/{ticket_id}/")
        bodies = [m["body"] for m in reporter.data["messages"]]
        self.assertNotIn("Refund this one, venue at fault", bodies)

        operator = self.client_for(self.support).get(f"/api/tickets/{ticket_id}/")
        self.assertEqual(len(operator.data["messages"]), 2)

    def test_reporter_cannot_write_an_internal_note(self):
        ticket_id = self.open_ticket(self.player).data["id"]
        self.client_for(self.player).post(
            f"/api/tickets/{ticket_id}/reply/",
            {"body": "sneaky", "is_internal": True},
            format="json",
        )
        self.assertFalse(TicketMessage.objects.get(body="sneaky").is_internal)

    def test_operator_assigns_and_resolves(self):
        ticket_id = self.open_ticket(self.player).data["id"]
        r = self.client_for(self.support).patch(
            f"/api/tickets/{ticket_id}/",
            {"assigned_to": self.support.pk, "status": TicketStatus.RESOLVED},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        ticket = Ticket.objects.get(pk=ticket_id)
        self.assertEqual(ticket.assigned_to, self.support)
        self.assertIsNotNone(ticket.resolved_at)

    def test_reporter_cannot_resolve_their_own_ticket(self):
        ticket_id = self.open_ticket(self.player).data["id"]
        self.client_for(self.player).patch(
            f"/api/tickets/{ticket_id}/", {"status": TicketStatus.RESOLVED}, format="json"
        )
        self.assertEqual(Ticket.objects.get(pk=ticket_id).status, TicketStatus.OPEN)

    def test_open_filter_covers_pending_too(self):
        first = self.open_ticket(self.player).data["id"]
        second = self.open_ticket(self.player).data["id"]
        c = self.client_for(self.support)
        c.patch(f"/api/tickets/{first}/", {"status": TicketStatus.PENDING}, format="json")
        c.patch(f"/api/tickets/{second}/", {"status": TicketStatus.CLOSED}, format="json")

        r = c.get("/api/tickets/?status=open")
        self.assertEqual([t["id"] for t in r.data], [first])

    def test_anonymous_cannot_open_a_ticket(self):
        r = APIClient().post("/api/tickets/", {"subject": "hello"}, format="json")
        self.assertEqual(r.status_code, 401)
