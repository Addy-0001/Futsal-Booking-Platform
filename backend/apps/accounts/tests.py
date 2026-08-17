from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from apps.venues.models import Venue

from .models import Membership, Perm, PlatformRole, User, VenueRole
from .validators import normalize_phone

GOOD = "+9779841234567"
PW = "correct-horse-9"


class PhoneValidationTests(TestCase):
    def test_normalizes_local_formats_to_e164(self):
        # Bare, spaced, trunk-prefixed, country-code-no-plus, and full E.164.
        for raw in [
            "9841234567",
            "+977 984-123-4567",
            "0984-123-4567",
            "977 9841234567",
            "+9779841234567",
        ]:
            self.assertEqual(normalize_phone(raw), GOOD, msg=raw)

    def test_rejects_landline(self):
        # Kathmandu landline. Valid number, cannot receive SMS.
        with self.assertRaises(ValidationError):
            normalize_phone("+97714445555")

    def test_rejects_foreign_and_malformed(self):
        for raw in ["+14155552671", "+977123", "", "not a phone"]:
            with self.assertRaises(ValidationError, msg=raw):
                normalize_phone(raw)


class AuthFlowTests(TestCase):
    def setUp(self):
        self.c = APIClient()

    def test_register_login_me(self):
        r = self.c.post(
            "/api/auth/register/",
            {"phone": "9841234567", "password": PW, "full_name": "Sabin Gurung"},
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["user"]["phone"], GOOD)
        self.assertIn("access", r.data)

        r = self.c.post("/api/auth/login/", {"phone": GOOD, "password": PW})
        self.assertEqual(r.status_code, 200, r.data)

        self.c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        me = self.c.get("/api/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["full_name"], "Sabin Gurung")
        self.assertEqual(me.data["memberships"], [])

    def test_landline_registration_rejected(self):
        r = self.c.post(
            "/api/auth/register/", {"phone": "+97714445555", "password": PW}
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("phone", r.data)

    def test_duplicate_phone_rejected_across_formats(self):
        User.objects.create_user(phone=GOOD, password=PW)
        r = self.c.post("/api/auth/register/", {"phone": "9841234567", "password": PW})
        self.assertEqual(r.status_code, 400)

    def test_wrong_password_does_not_leak_account_existence(self):
        User.objects.create_user(phone=GOOD, password=PW)
        known = self.c.post("/api/auth/login/", {"phone": GOOD, "password": "wrong-pw-here"})
        unknown = self.c.post(
            "/api/auth/login/", {"phone": "9812345678", "password": "wrong-pw-here"}
        )
        self.assertEqual(known.status_code, 400)
        self.assertEqual(str(known.data), str(unknown.data))

    def test_refresh_rotates_and_blacklists_the_old_token(self):
        User.objects.create_user(phone=GOOD, password=PW)
        login = self.c.post("/api/auth/login/", {"phone": GOOD, "password": PW})
        old = login.data["refresh"]

        first = self.c.post("/api/auth/refresh/", {"refresh": old})
        self.assertEqual(first.status_code, 200)
        self.assertNotEqual(first.data["refresh"], old)

        # Replaying the old refresh token must fail, or a stolen token lives forever.
        replay = self.c.post("/api/auth/refresh/", {"refresh": old})
        self.assertEqual(replay.status_code, 401)

    def test_logout_blacklists_refresh(self):
        User.objects.create_user(phone=GOOD, password=PW)
        login = self.c.post("/api/auth/login/", {"phone": GOOD, "password": PW})
        self.c.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")

        out = self.c.post("/api/auth/logout/", {"refresh": login.data["refresh"]})
        self.assertEqual(out.status_code, 205)

        reuse = APIClient().post("/api/auth/refresh/", {"refresh": login.data["refresh"]})
        self.assertEqual(reuse.status_code, 401)

    def test_me_requires_auth(self):
        self.assertEqual(self.c.get("/api/auth/me/").status_code, 401)


class VenueRbacTests(TestCase):
    def setUp(self):
        self.venue = Venue.objects.create(name="Dhanyentari Futsal", city="Kathmandu")
        self.other = Venue.objects.create(name="Prime Futsal", city="Lalitpur")
        self.user = User.objects.create_user(phone=GOOD, password=PW)

    def _member(self, role, **kw):
        return Membership.objects.create(user=self.user, venue=self.venue, role=role, **kw)

    def test_role_defaults(self):
        self._member(VenueRole.STAFF)
        perms = self.user.permissions_for(self.venue.id)
        self.assertIn(Perm.SLOT_MANAGE, perms)
        self.assertNotIn(Perm.STAFF_MANAGE, perms)
        self.assertNotIn(Perm.PAYOUT_VIEW, perms)

    def test_owner_holds_everything_manager_does_not_see_payouts(self):
        self._member(VenueRole.OWNER)
        self.assertIn(Perm.PAYOUT_VIEW, self.user.permissions_for(self.venue.id))

        Membership.objects.filter(user=self.user).update(role=VenueRole.MANAGER)
        self.user.refresh_from_db()
        perms = self.user.permissions_for(self.venue.id)
        self.assertNotIn(Perm.PAYOUT_VIEW, perms)
        self.assertIn(Perm.STAFF_MANAGE, perms)

    def test_extra_permissions_grant_beyond_role(self):
        self._member(VenueRole.STAFF, extra_permissions=[Perm.ANALYTICS_VIEW])
        self.assertIn(Perm.ANALYTICS_VIEW, self.user.permissions_for(self.venue.id))

    def test_permissions_do_not_leak_to_other_venues(self):
        self._member(VenueRole.OWNER)
        self.assertEqual(self.user.permissions_for(self.other.id), frozenset())

    def test_inactive_membership_grants_nothing(self):
        self._member(VenueRole.OWNER, is_active=False)
        self.assertEqual(self.user.permissions_for(self.venue.id), frozenset())

    def test_platform_admin_holds_every_permission_everywhere(self):
        admin = User.objects.create_user(
            phone="9812345678", password=PW, platform_role=PlatformRole.ADMIN
        )
        self.assertIn(Perm.PAYOUT_VIEW, admin.permissions_for(self.other.id))
        self.assertTrue(admin.is_platform_admin)

    def test_one_membership_per_venue(self):
        self._member(VenueRole.STAFF)
        with self.assertRaises(Exception):
            self._member(VenueRole.OWNER)
