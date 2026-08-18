"""Development seed data, one module-level function per feature.

Idempotent: safe to re-run. Every account shares one password so you can sign in
as anyone while developing. Refuses to run outside DEBUG.

    python manage.py seed              # everything
    python manage.py seed --only f01   # one feature
    python manage.py seed --fresh      # wipe seeded rows first
"""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Membership, PlatformRole, User, VenueRole
from apps.addons.models import AddOn
from apps.addons.services import set_order
from apps.billing.models import CommissionEntry, Settlement
from apps.billing.services import record_booking_commission
from apps.bookings.models import BlockedSlot, Booking, Source
from apps.bookings.models import Status as BookingStatus
from apps.bookings.services import create_booking
from apps.notifications.models import Template
from apps.notifications.services import ensure_templates
from apps.pricing.models import AppliesOn, Holiday, PriceRule, RuleKind
from apps.pricing.payments import Method, Payment
from apps.pricing.services import advance_due, quote
from apps.tournaments.models import (
    Format,
    Match,
    MatchStatus,
    Team,
    TeamStatus,
    Tournament,
    TournamentStatus,
)
from apps.matchmaking.models import (
    FreeAgent,
    GameJoin,
    GameListing,
    JoinPolicy,
    ListingStatus,
    SkillLevel,
)
from apps.matchmaking.services import join as join_game
from apps.regulars.models import RegularBooking, RegularWeek
from apps.regulars.services import (
    approve as approve_regular,
    reject as reject_regular,
    request_regular,
    upcoming_dates,
)
from apps.tournaments.services import (
    generate_fixtures,
    generate_knockout,
    record_result,
)
from apps.conduct.models import ConductRecord, Reason, Severity
from apps.reviews.models import Review, ReviewStatus
from apps.venues.models import Court, OpeningHours, Sport, Venue
from apps.waitlist.models import WaitlistEntry
from apps.waitlist.services import join as join_waitlist

PASSWORD = "booksal-dev-2026"

PLAYER_PHONES = ["9802400001", "9802400002", "9741500001"]


def _user(phone, full_name, **extra):
    existing = User.objects.by_phone(phone).first()
    if existing:
        return existing
    return User.objects.create_user(phone, PASSWORD, full_name=full_name, **extra)


def seed_f01(out):
    """Accounts, venues, and per-venue RBAC."""
    _user(
        "9801000001",
        "Rujal Shrestha",
        platform_role=PlatformRole.ADMIN,
        is_staff=True,
        is_superuser=True,
        email="rujal@booksal.app",
        phone_verified=True,
    )
    _user(
        "9801000002",
        "Anuska Rai",
        platform_role=PlatformRole.SUPPORT,
        is_staff=True,
        email="anuska@booksal.app",
        phone_verified=True,
    )

    venues = {
        "dhanyentari": Venue.objects.get_or_create(
            slug="dhanyentari-futsal",
            defaults={"name": "Dhanyentari Futsal", "city": "Kathmandu"},
        )[0],
        "prime": Venue.objects.get_or_create(
            slug="prime-futsal", defaults={"name": "Prime Futsal", "city": "Lalitpur"}
        )[0],
        "bhaktapur": Venue.objects.get_or_create(
            slug="bhaktapur-futsal",
            defaults={"name": "Bhaktapur Futsal", "city": "Bhaktapur"},
        )[0],
    }

    # (phone, name, venue key, role). Covers every role at least once, and one
    # person working two venues, because that is the case panels get wrong.
    staff = [
        ("9841100001", "Deepak Maharjan", "dhanyentari", VenueRole.OWNER),
        ("9841100002", "Sanjay Tamang", "dhanyentari", VenueRole.MANAGER),
        ("9841100003", "Nirajan Basnet", "dhanyentari", VenueRole.STAFF),
        ("9851200001", "Kiran Adhikari", "prime", VenueRole.OWNER),
        ("9861300001", "Pratik Suwal", "bhaktapur", VenueRole.OWNER),
        ("9861300002", "Sanjay Tamang", "bhaktapur", VenueRole.STAFF),
    ]
    for phone, name, key, role in staff:
        Membership.objects.get_or_create(
            user=_user(phone, name, phone_verified=True),
            venue=venues[key],
            defaults={"role": role},
        )

    # A staff member with one grant beyond their role, so permission overrides
    # are exercised by real data rather than only by tests.
    m = Membership.objects.get(
        user=User.objects.by_phone("9841100003").get(), venue=venues["dhanyentari"]
    )
    if not m.extra_permissions:
        m.extra_permissions = ["analytics.view"]
        m.save(update_fields=["extra_permissions"])

    players = list(
        zip(
            PLAYER_PHONES,
            ["Sabin Gurung", "Prakriti Karki", "Bibek Thapa"],
            ["sabin.gurung@gmail.com", "", "bibek.thapa@gmail.com"],
        )
    )
    for phone, name, email in players:
        _user(phone, name, email=email, phone_verified=True)

    out(f"F01: {User.objects.count()} users, {Venue.objects.count()} venues, "
        f"{Membership.objects.count()} memberships")


def seed_f02(out):
    """Sports, courts, opening hours, and a week of realistic bookings."""
    sports = {
        key: Sport.objects.get_or_create(
            name=name, defaults={"default_slot_minutes": minutes}
        )[0]
        for key, name, minutes in [
            ("futsal", "Futsal", 60),
            ("badminton", "Badminton", 60),
            ("basketball", "Basketball", 60),
            ("cricket", "Cricket Net", 30),
            ("swimming", "Swimming", 60),
        ]
    }

    venues = {v.slug: v for v in Venue.objects.all()}
    dhanyentari = venues["dhanyentari-futsal"]
    prime = venues["prime-futsal"]
    bhaktapur = venues["bhaktapur-futsal"]

    details = {
        "dhanyentari-futsal": {
            "address": "Chakrapath, Maharajgunj, Kathmandu",
            "phone": "+9779841100001",
            "description": (
                "A multi-sport hub off the Ring Road with two futsal pitches, a "
                "badminton hall, and a 25 metre pool."
            ),
        },
        "prime-futsal": {
            "address": "Jhamsikhel, Lalitpur",
            "phone": "+9779851200001",
            "description": "A single covered futsal pitch, open early and late.",
        },
        "bhaktapur-futsal": {
            "address": "Sallaghari, Bhaktapur",
            "phone": "+9779861300001",
            "description": (
                "One full-size pitch that plays as a single 7-a-side or splits "
                "into two 5-a-side courts."
            ),
        },
    }
    for slug, fields in details.items():
        Venue.objects.filter(slug=slug).update(**fields)

    # Opening hours. Dhanyentari opens earliest; Prime runs latest.
    hours = {
        dhanyentari: (time(6, 0), time(21, 0)),
        prime: (time(6, 0), time(22, 0)),
        bhaktapur: (time(6, 0), time(20, 0)),
    }
    for venue, (opens, closes) in hours.items():
        for weekday in range(7):
            OpeningHours.objects.get_or_create(
                venue=venue,
                weekday=weekday,
                defaults={"opens_at": opens, "closes_at": closes},
            )

    def court(venue, sport, name, **kw):
        return Court.objects.get_or_create(
            venue=venue, name=name, defaults={"sport": sports[sport], **kw}
        )[0]

    # Dhanyentari: several sports, several courts, plus a pool it does not book.
    court(dhanyentari, "futsal", "Futsal A", format="5-a-side", sort_order=1)
    court(dhanyentari, "futsal", "Futsal B", format="5-a-side", sort_order=2)
    court(dhanyentari, "badminton", "Badminton Court", format="singles", sort_order=3)
    court(
        dhanyentari,
        "swimming",
        "Swimming Pool",
        format="25m",
        is_bookable=False,
        sort_order=4,
    )

    # Prime: one venue, one court. Must not feel heavier than it is.
    court(prime, "futsal", "Main Pitch", format="5-a-side", sort_order=1)

    # Bhaktapur: the tree. Booking a half consumes the full pitch and vice versa.
    full = court(bhaktapur, "futsal", "Full Pitch", format="7-a-side", sort_order=1)
    half_a = court(bhaktapur, "futsal", "Half A", format="5-a-side", sort_order=2)
    half_b = court(bhaktapur, "futsal", "Half B", format="5-a-side", sort_order=3)
    for half in (half_a, half_b):
        if half.parent_id != full.pk:
            half.parent = full
            half.save(update_fields=["parent"])

    if Booking.objects.exists():
        out(
            f"F02: {Sport.objects.count()} sports, {Court.objects.count()} courts, "
            f"{Booking.objects.count()} bookings (existing, left alone)"
        )
        return

    # By phone, not by role: venue staff also carry platform_role "player", so
    # filtering on the role alone picks up owners and managers.
    players = [User.objects.by_phone(p).get() for p in PLAYER_PHONES]
    today = timezone.localtime(timezone.now()).date()

    # Evenings book out first here, so weight the seed that way.
    plan = [
        (1, half_a, 18, 19, players[0], None),
        (1, half_b, 18, 19, players[1], None),
        (1, full, 19, 20, players[2], None),
        (2, full, 17, 18, None, "Rajesh Shakya"),
        (2, half_a, 19, 20, players[0], None),
        (1, "prime-main", 7, 8, players[1], None),
        (2, "prime-main", 20, 21, players[2], None),
        (1, "dhanyentari-a", 18, 19, players[0], None),
        (1, "dhanyentari-b", 18, 19, None, "Milan Shrestha"),
        (3, "dhanyentari-badminton", 16, 17, players[1], None),
    ]
    lookup = {
        "prime-main": Court.objects.get(venue=prime, name="Main Pitch"),
        "dhanyentari-a": Court.objects.get(venue=dhanyentari, name="Futsal A"),
        "dhanyentari-b": Court.objects.get(venue=dhanyentari, name="Futsal B"),
        "dhanyentari-badminton": Court.objects.get(venue=dhanyentari, name="Badminton Court"),
    }

    tz = timezone.get_current_timezone()
    made = 0
    for offset, target, start_h, end_h, user, guest in plan:
        c = lookup[target] if isinstance(target, str) else target
        day = today + timedelta(days=offset)
        start = timezone.make_aware(datetime.combine(day, time(start_h)), tz)
        end = timezone.make_aware(datetime.combine(day, time(end_h)), tz)
        try:
            create_booking(
                c,
                start,
                end,
                user=user,
                guest_name=guest or "",
                source=Source.COUNTER if guest else Source.ONLINE,
            )
            made += 1
        except DjangoValidationError:
            # Slot already gone, or the venue is shut then. Seeds should not
            # fight the conflict engine; skipping proves it is working.
            pass

    # One maintenance block, so blocked slots show up in both UIs.
    BlockedSlot.objects.get_or_create(
        court=full,
        start_at=timezone.make_aware(datetime.combine(today + timedelta(days=2), time(6)), tz),
        end_at=timezone.make_aware(datetime.combine(today + timedelta(days=2), time(8)), tz),
        defaults={"reason": "Ground maintenance"},
    )

    out(
        f"F02: {Sport.objects.count()} sports, {Court.objects.count()} courts, "
        f"{made} bookings, 1 blocked slot"
    )


def seed_f03(out):
    """Pricing brackets, holiday rates, advances, and recorded payments."""
    venues = {v.slug: v for v in Venue.objects.all()}
    dhanyentari = venues["dhanyentari-futsal"]
    prime = venues["prime-futsal"]
    bhaktapur = venues["bhaktapur-futsal"]

    def rule(venue, name, **kw):
        return PriceRule.objects.get_or_create(venue=venue, name=name, defaults=kw)[0]

    # Dhanyentari: the three brackets from the brief, plus weekend and holiday
    # surcharges. Badminton is priced separately and cheaper.
    rule(dhanyentari, "Morning", amount=Decimal("1200"), starts_at=time(6), ends_at=time(11))
    rule(dhanyentari, "Daytime", amount=Decimal("1000"), starts_at=time(11), ends_at=time(17))
    rule(dhanyentari, "Evening", amount=Decimal("1500"), starts_at=time(17), ends_at=time(21))
    rule(
        dhanyentari,
        "Public holiday",
        kind=RuleKind.SURCHARGE,
        applies_on=AppliesOn.HOLIDAY,
        multiplier=Decimal("2"),
    )
    rule(
        dhanyentari,
        "Weekend evenings",
        kind=RuleKind.SURCHARGE,
        applies_on=AppliesOn.WEEKDAYS,
        weekdays=[5, 6],
        starts_at=time(17),
        ends_at=time(21),
        multiplier=Decimal("1.25"),
    )
    badminton = Court.objects.filter(venue=dhanyentari, name="Badminton Court").first()
    if badminton:
        rule(dhanyentari, "Badminton", court=badminton, amount=Decimal("600"))

    # Prime: one flat rate all day. The simple venue stays simple.
    rule(prime, "Standard", amount=Decimal("1100"))

    # Bhaktapur: the full pitch costs more than a half, so the court tree and
    # the price tree line up.
    full = Court.objects.filter(venue=bhaktapur, name="Full Pitch").first()
    rule(bhaktapur, "Half court", amount=Decimal("900"), starts_at=time(6), ends_at=time(17))
    rule(
        bhaktapur, "Half court evening", amount=Decimal("1300"), starts_at=time(17), ends_at=time(20)
    )
    if full:
        rule(bhaktapur, "Full pitch", court=full, amount=Decimal("1600"),
             starts_at=time(6), ends_at=time(17))
        rule(bhaktapur, "Full pitch evening", court=full, amount=Decimal("2200"),
             starts_at=time(17), ends_at=time(20))
    # Bhaktapur names a flat holiday number instead of a multiple. It overrides
    # the bracket and ignores surcharges, so both styles exist in the seed.
    rule(
        bhaktapur,
        "Holiday flat rate",
        kind=RuleKind.OVERRIDE,
        applies_on=AppliesOn.HOLIDAY,
        amount=Decimal("2500"),
    )

    # A holiday inside the seeded booking window, so surcharges are visible.
    today = timezone.localtime(timezone.now()).date()
    for venue in (dhanyentari, bhaktapur):
        Holiday.objects.get_or_create(
            venue=venue, date=today + timedelta(days=3), defaults={"name": "Constitution Day"}
        )

    # Bhaktapur asks for 30% up front; Prime takes a flat 500; Dhanyentari
    # collects after the game. All three policies exercised.
    Venue.objects.filter(pk=bhaktapur.pk).update(advance_type="percent", advance_value=30)
    Venue.objects.filter(pk=prime.pk).update(advance_type="flat", advance_value=500)

    # Re-price bookings made before F03 existed, so the seed is coherent.
    repriced = 0
    for booking in Booking.objects.select_related("court__venue", "court__sport"):
        if booking.price is not None:
            continue
        priced = quote(booking.court, booking.start_at, booking.end_at)
        booking.price = priced["amount"]
        booking.price_breakdown = priced["breakdown"]
        booking.advance_due = advance_due(booking.court.venue, priced["amount"])
        booking.save(update_fields=["price", "price_breakdown", "advance_due"])
        repriced += 1

    if Payment.objects.exists():
        out(f"F03: {PriceRule.objects.count()} price rules, payments already present")
        return

    staff = User.objects.by_phone("9861300002").first()
    priced = list(Booking.objects.filter(price__isnull=False).order_by("start_at"))

    # A realistic spread: some settled, some part-paid on an advance, some still
    # owing. An empty payments table would make the admin screens look broken.
    made = 0
    for i, booking in enumerate(priced):
        if i % 3 == 0:
            Payment.objects.create(
                booking=booking, amount=booking.price, method=Method.CASH, recorded_by=staff
            )
            made += 1
        elif i % 3 == 1 and booking.advance_due > 0:
            Payment.objects.create(
                booking=booking,
                amount=booking.advance_due,
                method=Method.ESEWA,
                is_advance=True,
                note="Advance to hold the slot",
                recorded_by=staff,
            )
            made += 1

    out(
        f"F03: {PriceRule.objects.count()} price rules, {Holiday.objects.count()} holidays, "
        f"{repriced} bookings priced, {made} payments"
    )


def seed_f05(out):
    """Negotiated commission rates, and a settled invoice to show the cycle."""
    rates = {
        # Busiest venue, so it negotiated the best rate.
        "dhanyentari-futsal": Decimal("7.50"),
        "prime-futsal": Decimal("12.00"),
        "bhaktapur-futsal": Decimal("10.00"),
    }
    for slug, rate in rates.items():
        Venue.objects.filter(slug=slug).update(commission_percent=rate)

    # F02 created its bookings before commission existed. Backfill so the
    # ledger matches the bookings that are actually in the database.
    backfilled = 0
    for booking in Booking.objects.select_related("court__venue").exclude(
        status=BookingStatus.CANCELLED
    ):
        if record_booking_commission(booking):
            backfilled += 1

    if Settlement.objects.exists():
        out(f"F05: rates set, {CommissionEntry.objects.count()} ledger entries (existing)")
        return

    # One venue is invoiced and paid, so the panel shows a finished cycle rather
    # than every venue sitting in the same state.
    prime = Venue.objects.get(slug="prime-futsal")
    today = timezone.localtime(timezone.now()).date()
    settlement = Settlement.objects.create(
        venue=prime,
        period_start=today - timedelta(days=30),
        period_end=today,
        reference="NIC-4471",
    )
    CommissionEntry.objects.filter(venue=prime, settlement__isnull=True).update(
        settlement=settlement
    )
    settlement.recalculate()
    if settlement.total > 0:
        settlement.mark_paid("NIC-4471")
    else:
        settlement.delete()

    out(
        f"F05: rates 7.5-12%, {backfilled} commission entries, "
        f"{Settlement.objects.count()} settlement"
    )


def seed_f07(out):
    """Message templates and per-venue notification settings."""
    created = ensure_templates()

    # Bhaktapur reminds early and tells its staff; Prime is quieter; Dhanyentari
    # has notifications off entirely, so the "disabled" path is visible too.
    settings_by_slug = {
        "bhaktapur-futsal": {
            "notifications_enabled": True,
            "reminder_hours": 4,
            "notify_staff_on_booking": True,
        },
        "prime-futsal": {
            "notifications_enabled": True,
            "reminder_hours": 2,
            "notify_staff_on_booking": False,
        },
        "dhanyentari-futsal": {"notifications_enabled": False, "reminder_hours": 3},
    }
    for slug, fields in settings_by_slug.items():
        Venue.objects.filter(slug=slug).update(**fields)

    out(
        f"F07: {Template.objects.count()} templates ({created} new), "
        f"notification settings on {len(settings_by_slug)} venues"
    )


def seed_f08(out):
    """One finished knockout and one league mid-season, so both shapes exist."""
    if Tournament.objects.exists():
        out(f"F08: {Tournament.objects.count()} tournaments (existing, left alone)")
        return

    bhaktapur = Venue.objects.get(slug="bhaktapur-futsal")
    dhanyentari = Venue.objects.get(slug="dhanyentari-futsal")
    futsal = Sport.objects.get(name="Futsal")
    today = timezone.localtime(timezone.now()).date()

    def add_teams(tournament, names, accepted=True):
        for i, name in enumerate(names):
            Team.objects.create(
                tournament=tournament,
                name=name,
                captain_name=f"Captain {i + 1}",
                captain_phone=f"98024001{i:02d}",
                status=TeamStatus.ACCEPTED if accepted else TeamStatus.PENDING,
                seed=i,
                amount_paid=tournament.entry_fee if accepted and i % 2 == 0 else Decimal("0"),
            )

    # A knockout that already happened, so a completed bracket is visible.
    cup = Tournament.objects.create(
        venue=bhaktapur,
        sport=futsal,
        name="Bhaktapur Dashain Cup",
        format=Format.KNOCKOUT,
        starts_on=today - timedelta(days=7),
        ends_on=today - timedelta(days=5),
        entry_fee=Decimal("2500"),
        max_teams=8,
        status=TournamentStatus.CLOSED,
        description="Eight-team knockout over a weekend.",
    )
    add_teams(
        cup,
        ["Sallaghari FC", "Thimi Warriors", "Suryabinayak SC", "Katunje United",
         "Balkot Boys", "Jagati Rangers"],
    )
    generate_fixtures(cup)
    # Play it through, so the bracket shows a champion.
    for round_number in sorted(set(cup.matches.values_list("round_number", flat=True))):
        for match in cup.matches.filter(
            round_number=round_number, status=MatchStatus.SCHEDULED
        ):
            match.refresh_from_db()
            if not (match.home_id and match.away_id):
                continue
            record_result(match, 3, 1)

    # A league still being played, with a table worth looking at.
    league = Tournament.objects.create(
        venue=dhanyentari,
        sport=futsal,
        name="Kathmandu Evening League",
        format=Format.LEAGUE,
        starts_on=today + timedelta(days=2),
        ends_on=today + timedelta(days=30),
        registration_closes_on=today + timedelta(days=1),
        entry_fee=Decimal("5000"),
        # Room left on purpose, so the public entry path is reachable.
        max_teams=8,
        status=TournamentStatus.OPEN,
        description="Six teams, everyone plays everyone once, Tuesday and Thursday evenings.",
    )
    add_teams(
        league,
        ["Maharajgunj FC", "Chakrapath United", "Baluwatar Boys", "Lazimpat SC"],
    )
    # Two entries still waiting on the venue, so the approval queue is not empty.
    add_teams(league, ["Basundhara Rovers", "Chabahil XI"], accepted=False)

    # Groups then knockout: the group stage is decided and the bracket is drawn,
    # with the final still to play. Shows both halves of the format at once.
    worldcup = Tournament.objects.create(
        venue=bhaktapur,
        sport=futsal,
        name="Bhaktapur Champions Trophy",
        format=Format.GROUPS,
        starts_on=today - timedelta(days=3),
        ends_on=today + timedelta(days=1),
        entry_fee=Decimal("4000"),
        max_teams=8,
        group_count=2,
        qualifiers_per_group=2,
        status=TournamentStatus.CLOSED,
        description="Eight teams, two groups, top two from each into the semi-finals.",
    )
    add_teams(
        worldcup,
        ["Bagmati Rovers", "Nagarkot United", "Duwakot FC", "Sano Thimi SC",
         "Gatthaghar Athletic", "Lokanthali XI", "Radhe Radhe FC", "Sirutar Stars"],
    )
    generate_fixtures(worldcup)
    # Vary the scores so the tables separate on goal difference, not just points.
    for i, match in enumerate(
        worldcup.matches.filter(group__isnull=False).order_by("round_number", "order")
    ):
        record_result(match, 3 - (i % 3), i % 3)
    generate_knockout(worldcup)
    # Play the semis, leave the final.
    for match in worldcup.matches.filter(group__isnull=True).order_by("round_number"):
        match.refresh_from_db()
        if match.feeds_into_id and match.home_id and match.away_id:
            record_result(match, 2, 1)

    out(
        f"F08: {Tournament.objects.count()} tournaments, "
        f"{Team.objects.count()} teams, {Match.objects.count()} fixtures"
    )


def seed_f09(out):
    """A board with games in every state, and a few free agents."""
    if GameListing.objects.exists():
        out(f"F09: {GameListing.objects.count()} listings (existing, left alone)")
        return

    futsal = Sport.objects.get(name="Futsal")
    bhaktapur = Venue.objects.get(slug="bhaktapur-futsal")
    dhanyentari = Venue.objects.get(slug="dhanyentari-futsal")

    sabin = User.objects.by_phone("9802400001").get()
    prakriti = User.objects.by_phone("9802400002").get()
    bibek = User.objects.by_phone("9741500001").get()
    now = timezone.now()

    # Instant join, one spot already taken, so the counter is not at zero.
    friday = GameListing.objects.create(
        host=sabin,
        sport=futsal,
        title="Need 2 for Friday evening",
        venue=bhaktapur,
        starts_at=now + timedelta(days=2, hours=4),
        spots_needed=3,
        cost_per_head=Decimal("250"),
        level=SkillLevel.CASUAL,
        notes="Friendly game, all welcome. We are 5, need 3 more.",
    )
    join_game(friday, prakriti)

    # Approval, with someone waiting, so the host has something to decide.
    competitive = GameListing.objects.create(
        host=bibek,
        sport=futsal,
        title="Competitive 5-a-side, Sunday",
        venue=dhanyentari,
        starts_at=now + timedelta(days=4, hours=3),
        spots_needed=2,
        cost_per_head=Decimal("300"),
        level=SkillLevel.COMPETITIVE,
        join_policy=JoinPolicy.APPROVAL,
        notes="Decent standard please. Message before joining.",
    )
    join_game(competitive, prakriti, "Played league last season.")

    # No venue on Booksal, just an area.
    GameListing.objects.create(
        host=prakriti,
        sport=futsal,
        title="Anyone free in Koteshwor tomorrow?",
        area="Koteshwor",
        starts_at=now + timedelta(days=1, hours=5),
        spots_needed=4,
        level=SkillLevel.ANY,
        notes="Ground not booked yet, sorting it once we have numbers.",
    )

    # Already kicked off, so the board shows an expired one too.
    GameListing.objects.create(
        host=sabin,
        sport=futsal,
        title="Last night's game",
        venue=bhaktapur,
        starts_at=now - timedelta(days=1),
        spots_needed=2,
        status=ListingStatus.EXPIRED,
    )

    agents = [
        (bibek, "Bhaktapur, Thimi", "Tuesday and Thursday evenings", "Defence",
         SkillLevel.INTERMEDIATE),
        (prakriti, "Kathmandu, Koteshwor", "Weekends, any time", "Anywhere",
         SkillLevel.CASUAL),
    ]
    for player, areas, availability, position, level in agents:
        agent = FreeAgent.objects.create(
            player=player,
            areas=areas,
            availability=availability,
            position=position,
            level=level,
            note="Happy to fill in at short notice.",
        )
        agent.sports.add(futsal)

    out(
        f"F09: {GameListing.objects.count()} listings, "
        f"{GameJoin.objects.count()} joins, {FreeAgent.objects.count()} free agents"
    )


def seed_f06(out):
    """Regulars in every state: running, waiting, declined, and one with a gap."""
    if RegularBooking.objects.exists():
        out(f"F06: {RegularBooking.objects.count()} regulars (existing, left alone)")
        return

    bhaktapur = Venue.objects.get(slug="bhaktapur-futsal")
    dhanyentari = Venue.objects.get(slug="dhanyentari-futsal")
    owner = User.objects.by_phone("9841100001").get()
    sabin = User.objects.by_phone("9802400001").get()
    prakriti = User.objects.by_phone("9802400002").get()
    bibek = User.objects.by_phone("9741500001").get()

    def court_at(venue):
        return venue.courts.filter(is_active=True, parent__isnull=True).first()

    bhakta_court = court_at(bhaktapur)
    dhanya_court = court_at(dhanyentari)

    # Running, at a negotiated rate: the classic "same crowd every Wednesday".
    wednesday = request_regular(
        court=bhakta_court,
        user=sabin,
        weekday=2,
        start_time=time(19),
        end_time=time(20),
        message="Same eight of us, been playing here two years.",
    )
    approve_regular(wednesday, by=owner, rate=Decimal("1200"))

    # Running at normal rates, with one week blocked out beforehand so a skipped
    # week is visible without having to wait for a real clash.
    friday = request_regular(
        court=dhanya_court,
        user=bibek,
        weekday=4,
        start_time=time(7),
        end_time=time(8),
        message="Morning game before work.",
    )
    clash_date = upcoming_dates(friday, 3)[2]
    tz = timezone.get_current_timezone()
    BlockedSlot.objects.create(
        court=dhanya_court,
        start_at=timezone.make_aware(datetime.combine(clash_date, time(7)), tz),
        end_at=timezone.make_aware(datetime.combine(clash_date, time(8)), tz),
        reason="Court maintenance",
    )
    approve_regular(friday, by=owner)

    # Waiting on the venue, so the approval queue is not empty.
    request_regular(
        court=bhakta_court,
        user=prakriti,
        weekday=6,
        start_time=time(17),
        end_time=time(18),
        message="Sunday evenings, women's team. Can we get a standing slot?",
    )

    # Declined, so the rejected state is reachable in the panel.
    declined = request_regular(
        court=bhakta_court,
        user=prakriti,
        weekday=5,
        start_time=time(18),
        end_time=time(19),
        message="Saturday evenings.",
    )
    reject_regular(
        declined, by=owner, reason="Saturday nights are held for the evening league."
    )

    out(
        f"F06: {RegularBooking.objects.count()} regulars, "
        f"{RegularWeek.objects.count()} weeks held"
    )


def seed_f10(out):
    """A catalogue per venue, and extras on a few existing bookings."""
    if AddOn.objects.exists():
        out(f"F10: {AddOn.objects.count()} add-ons (existing, left alone)")
        return

    venues = {v.slug: v for v in Venue.objects.all()}
    futsal = Sport.objects.get(name="Futsal")
    badminton = Sport.objects.get(name="Badminton")

    # (venue slug, sport or None, name, price, unit, cap)
    catalogue = [
        # Dhanyentari runs several sports, so it has both shared and sport-only kit.
        ("dhanyentari-futsal", None, "Water", "60", "1L bottle", 30),
        ("dhanyentari-futsal", None, "Cola", "80", "can", 30),
        ("dhanyentari-futsal", futsal, "Bibs", "200", "set of 6", 4),
        ("dhanyentari-futsal", futsal, "Futsal boots", "300", "pair", 12),
        ("dhanyentari-futsal", badminton, "Racket hire", "150", "racket", 8),
        ("dhanyentari-futsal", badminton, "Shuttles", "450", "tube", 6),
        # Bhaktapur keeps it simple.
        ("bhaktapur-futsal", None, "Water", "50", "1L bottle", 24),
        ("bhaktapur-futsal", futsal, "Bibs", "150", "set of 6", 4),
        ("bhaktapur-futsal", futsal, "Match ball", "100", "", 2),
        # Prime charges more, and lends out a keeper kit nobody else does.
        ("prime-futsal", None, "Water", "70", "1L bottle", 20),
        ("prime-futsal", futsal, "Bibs", "250", "set of 6", 4),
        ("prime-futsal", futsal, "Goalkeeper gloves", "200", "pair", 4),
    ]
    for order, (slug, sport, name, price, unit, cap) in enumerate(catalogue):
        AddOn.objects.create(
            venue=venues[slug],
            sport=sport,
            name=name,
            price=Decimal(price),
            unit=unit,
            max_per_booking=cap,
            sort_order=order,
        )

    # Put extras on some of F02's bookings, so totals and cash-up have something
    # to show. Only upcoming futsal bookings, and only some of them: a venue
    # where every booking has an order would not look real.
    upcoming = list(
        Booking.objects.filter(
            status=BookingStatus.CONFIRMED,
            start_at__gte=timezone.now(),
            court__sport=futsal,
        ).select_related("court__venue")[:6]
    )
    baskets = [
        {"Bibs": 1},
        {"Water": 4},
        {"Bibs": 2, "Water": 6},
        {"Match ball": 1, "Water": 2},
    ]
    ordered = 0
    for booking, basket in zip(upcoming, baskets):
        items = []
        for name, quantity in basket.items():
            addon = AddOn.objects.filter(
                venue=booking.court.venue, name=name, is_active=True
            ).first()
            if addon:
                items.append({"addon": addon.id, "quantity": quantity})
        if items:
            set_order(booking, items, allow_past=True)
            ordered += 1

    out(
        f"F10: {AddOn.objects.count()} add-ons across {len(venues)} venues, "
        f"{ordered} bookings with extras"
    )


def seed_f11(out):
    """A queue on the busiest evening slots, so demand is visible."""
    if WaitlistEntry.objects.exists():
        out(f"F11: {WaitlistEntry.objects.count()} waitlist entries (existing, left alone)")
        return

    players = [User.objects.by_phone(p).get() for p in PLAYER_PHONES]
    # Queue on slots F02 already filled: a waitlist on a free slot is refused,
    # which is the point of the feature.
    taken = list(
        Booking.objects.filter(
            status=BookingStatus.CONFIRMED, start_at__gte=timezone.now()
        ).select_related("court")[:3]
    )

    joined = 0
    for index, booking in enumerate(taken):
        # Two people on the first slot, one on the rest, so the demand list has
        # something to rank.
        for player in players[: 2 if index == 0 else 1]:
            if booking.user_id == player.id:
                continue
            try:
                join_waitlist(booking.court, booking.start_at, booking.end_at, player)
                joined += 1
            except DjangoValidationError:
                continue

    out(f"F11: {joined} waitlist entries on {len(taken)} taken slots")


def seed_f12(out):
    """Reviews across the range, including one hidden and one replied to."""
    if Review.objects.exists():
        out(f"F12: {Review.objects.count()} reviews (existing, left alone)")
        return

    players = [User.objects.by_phone(p).get() for p in PLAYER_PHONES]
    # Only played games can be reviewed, which is the whole rule. Back-date a
    # few of F02's bookings so there is something to rate.
    played = list(
        Booking.objects.filter(
            status=BookingStatus.CONFIRMED, user__isnull=False
        ).select_related("court__venue")[:6]
    )
    for index, booking in enumerate(played):
        Booking.objects.filter(pk=booking.pk).update(
            start_at=timezone.now() - timedelta(days=index + 2, hours=1),
            end_at=timezone.now() - timedelta(days=index + 2),
        )
        booking.refresh_from_db()

    written = [
        (5, 5, 5, 4, "Best surface in the valley. Lights are proper too.", ""),
        (4, 4, 3, 4, "Good pitch, floodlights flicker a bit on one side.",
         "Thanks, we replaced that fitting last week."),
        (2, 2, 1, 2, "Half the lights were out and the changing room was locked.", ""),
        (5, 5, 4, 5, "Turned up, played, went home. Exactly what I want.", ""),
        (3, 3, 3, 2, "Fine pitch, no water in the taps.", ""),
        (1, 1, 1, 1, "RUBBISH!!! worst place ever do not book", ""),
    ]
    for booking, (rating, court, light, facilities, comment, reply) in zip(played, written):
        review = Review.objects.create(
            booking=booking,
            venue=booking.court.venue,
            author=booking.user,
            rating=rating,
            court_quality=court,
            lighting=light,
            facilities=facilities,
            comment=comment,
            reply=reply,
            replied_at=timezone.now() if reply else None,
        )
        # The last one is the moderation case: a rant with nothing in it.
        if rating == 1 and "RUBBISH" in comment:
            review.status = ReviewStatus.HIDDEN
            review.hidden_reason = "No substance, all caps, reported by the venue."
            review.save(update_fields=["status", "hidden_reason"])

    out(
        f"F12: {Review.objects.count()} reviews, "
        f"{Review.objects.filter(status=ReviewStatus.HIDDEN).count()} hidden"
    )


def seed_f15(out):
    """A flag, a venue ban with an end date, and one platform-wide ban."""
    if ConductRecord.objects.exists():
        out(f"F15: {ConductRecord.objects.count()} conduct records (existing, left alone)")
        return

    bhaktapur = Venue.objects.get(slug="bhaktapur-futsal")
    owner = User.objects.by_phone("9861300001").get()
    boss = User.objects.by_phone("9801000001").get()

    # A flag: staff see a note, the number can still book. The common case.
    ConductRecord.objects.create(
        venue=bhaktapur,
        phone="+9779800000011",
        severity=Severity.FLAG,
        reason=Reason.BEHAVIOUR,
        note="Argued with staff about the score. Keep an eye out.",
        created_by=owner,
    )

    # A venue ban with an end date, which is what a venue ban should look like.
    ConductRecord.objects.create(
        venue=bhaktapur,
        phone="+9779800000012",
        severity=Severity.BAN,
        reason=Reason.NO_SHOW,
        note="Four no-shows in a month, never answered the phone.",
        expires_at=timezone.now() + timedelta(days=60),
        created_by=owner,
    )

    # Platform-wide, which only an operator can impose.
    ConductRecord.objects.create(
        venue=None,
        phone="+9779800000013",
        severity=Severity.BAN,
        reason=Reason.DAMAGE,
        note="Broke a goal frame and refused to pay. Reported by two venues.",
        expires_at=timezone.now() + timedelta(days=180),
        created_by=boss,
    )

    # Lifted, so the inactive state is reachable.
    ConductRecord.objects.create(
        venue=bhaktapur,
        phone="+9779800000014",
        severity=Severity.BAN,
        reason=Reason.UNPAID,
        note="Settled up the following week.",
        expires_at=timezone.now() + timedelta(days=30),
        lifted_at=timezone.now(),
        lifted_by=owner,
        created_by=owner,
    )

    out(
        f"F15: {ConductRecord.objects.count()} conduct records, "
        f"{ConductRecord.objects.filter(venue__isnull=True).count()} platform-wide"
    )


FEATURES = {
    "f01": seed_f01,
    "f02": seed_f02,
    "f03": seed_f03,
    "f05": seed_f05,
    "f06": seed_f06,
    "f07": seed_f07,
    "f08": seed_f08,
    "f09": seed_f09,
    "f10": seed_f10,
    "f11": seed_f11,
    "f12": seed_f12,
    "f15": seed_f15,
}


class Command(BaseCommand):
    help = "Load development seed data."

    def add_arguments(self, parser):
        parser.add_argument("--only", help="Comma-separated feature ids, e.g. f01,f02")
        parser.add_argument(
            "--fresh", action="store_true", help="Delete seeded rows before loading."
        )

    @transaction.atomic
    def handle(self, *args, **opts):
        if not settings.DEBUG:
            raise CommandError("Refusing to seed with DEBUG=False.")

        chosen = (
            [f.strip() for f in opts["only"].split(",")] if opts["only"] else list(FEATURES)
        )
        unknown = set(chosen) - set(FEATURES)
        if unknown:
            raise CommandError(f"Unknown feature(s): {', '.join(sorted(unknown))}")

        if opts["fresh"]:
            GameJoin.objects.all().delete()
            GameListing.objects.all().delete()
            FreeAgent.objects.all().delete()
            Match.objects.all().delete()
            Team.objects.all().delete()
            Tournament.objects.all().delete()
            Settlement.objects.all().delete()
            CommissionEntry.objects.all().delete()
            Payment.objects.all().delete()
            PriceRule.objects.all().delete()
            Holiday.objects.all().delete()
            Booking.objects.all().delete()
            BlockedSlot.objects.all().delete()
            Court.objects.all().delete()
            Sport.objects.all().delete()
            Venue.objects.all().delete()
            User.objects.all().delete()
            self.stdout.write(self.style.WARNING("Wiped seeded data."))

        # Templates first: any feature that creates a booking will try to send a
        # confirmation, and without a template that send is silently skipped.
        ensure_templates()

        for key in chosen:
            FEATURES[key](lambda m: self.stdout.write(self.style.SUCCESS(m)))

        self.stdout.write(f"\nEvery seeded account uses the password: {PASSWORD}")
        self.stdout.write("Platform admin  9801000001  |  Venue owner  9841100001")
        self.stdout.write("Player          9802400001")
