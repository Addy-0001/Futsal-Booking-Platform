# F15 Seed Data — Blacklisting and Player Penalties

Loaded by `python manage.py seed --only f15`. Depends on F01 and F02.

## Keyed on the phone number, not the account

A player who no-shows three times and opens a new account is the same person with the same
number. And a venue's walk-in bookings have a number but no account at all.

So a record is against a **phone number**. It catches both cases with one rule.

## Seeded records

| Number | What | Scope | Note |
|---|---|---|---|
| …0011 | **flag** | Bhaktapur | Argued with staff. Can still book. |
| …0012 | **ban**, 60 days | Bhaktapur | Four no-shows in a month |
| …0013 | **ban**, 180 days | **every venue** | Broke a goal frame, refused to pay |
| …0014 | ban, **lifted** | Bhaktapur | Settled up the following week |

## Flag versus ban

A **flag** is a note. Staff see it when they check the number; booking still works. This is
the common case and should stay the common case.

A **ban** refuses the booking. Enforced inside `create_booking`, so the counter, the public
site and the seed all behave the same way — there is no path around it.

## Scope is the important decision

**A venue's ban applies at that venue only.** One venue's dispute is not grounds for
locking somebody out of every pitch in the valley, and a platform that let venues do that
to each other's customers would be worth less to everybody.

Only an operator can set `venue = null`, which applies everywhere. The seed has exactly one
of those, for damage reported by two venues.

A venue **can see** a platform-wide record against a number — it should know why somebody
is blocked — but cannot lift it. The API returns a 403 saying to contact support.

## Bans should expire

A venue ban asks for an end date; the admin form says so and hints that leaving it blank
means indefinitely. A permanent ban should be a decision somebody makes, not the thing that
happens when a field is left empty.

An expired record stops blocking on its own, with no sweep needed: `active_records` filters
on `expires_at`.

## Evidence, not memory

The venue screen leads with **Kept not turning up** — numbers with three or more no-shows
at that venue, with the count and the last date, and a Flag button that pre-fills the
number and the reason. A venue asked to flag bad players needs the evidence in front of it,
not a box to type a number into from memory.

Numbers already flagged are marked as such, so nobody double-flags.

## Who can do what

`conduct.manage` is a new permission held by owners and managers. Counter staff cannot ban
anyone — but they **can** check a number before taking a walk-in, under `booking.create`,
which is the thing they actually need.

## What to try

- Venue panel as **Pratik** (`9861300001`, Bhaktapur) → **Problem numbers**.
- The seeded flag, ban, and the platform-wide one, which shows *Contact support* instead of
  a Lift button.
- Sign in as **Sanjay** (`9861300002`, staff): no such tab, and the API 403s.
- Mark three bookings as no-show on the Bookings screen, then reload: the number appears
  under *Kept not turning up* with a Flag button.
- Ban your own number at Bhaktapur, then try to book there on the public site: refused,
  with the date it lifts. Book at Dhanyentari instead: fine.
- In the platform panel, **Problem numbers** can ban across every venue. Everything there
  is written to the activity log.
