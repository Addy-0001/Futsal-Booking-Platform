# Booksal — Feature Backlog

Adamya writes features here. Claude implements **one at a time**, across all four
surfaces, then marks it complete.

## How to write a feature

```
## F01 — Short name
What it does, in a sentence or two. Any rules that aren't obvious
(who can do it, what it must not allow, edge cases you care about).
```

Claude fills in the surface checkboxes and the status when picking it up.

## Legend

`[ ]` not started · `[~]` in progress · `[x]` done · `[-]` not applicable to that surface

---

<!-- Add features below this line. -->
## F01 — Authentication and Authorization. [x] DONE 2026-08-17
We will be using phone number based authentication and authorization. The user will have to input their phone number based on the region they are from. So we accept mobile numbers only because, in the final form of the finished product the OTP will be sent to their number via SMS. Landlines can't accept SMS. For now, we will be accepting phone number based authentication - phone number, password. The authentication will be handled using JWT auth and refresh tokens. You implement the rest

**Decisions:** Nepal (+977) only. Phone required and is the sole login credential; email
optional profile field. Full per-venue RBAC (chosen over a global role field).

| Surface | Status | What shipped |
|---|---|---|
| backend | `[x]` | Custom `User` (phone unique, E.164, mobile-only via libphonenumber), `Membership` per-venue RBAC with 9 permission codes, JWT with rotation + blacklist, 6 endpoints, 17 tests |
| admin | `[x]` | Login, Pinia auth store, refresh-on-401 client, route guard, venue switcher, `can()` permission helper |
| superadmin | `[x]` | Login gated on `platform_role`, separate token namespace, admin-vs-support split |
| frontend | `[x]` | SSR-safe cookie auth, register + login + account pages, `auth`/`guest` middleware |

**Deferred to later features:** OTP delivery over SMS (schema has `phone_verified`, nothing
writes it yet), password reset, staff invite flow, per-venue RBAC management UI.
## F02 - Avenue and court system [x] DONE 2026-08-17
We will have the following architecture setting up the futsal avenue and court. 
Avenue -> Court (Can be multiple or multiple Types) -> Booking for a certain court. 
Let's take three examples:
* There is a futsal called Dhanyentari Futsal. It's a multi-sport hub. It has - futsal (2 courts), badminton (1 court), Swimming (1 pool). The owner / manager of this sports venue should be able to manage all of the platforms here (except swimming pool)
* There is another futsal called Prime Futsal. It's a single venue with a single court. The owner/manager should be able to maange that platform here as well without any fuss. 
* There is a futsal called Bhaktapur Futsal. It is a multi court system. Meaning, it can be used as a single 7-a-side futsal, or it can be used a two 5-a-side futsals. The owner should be able to manage the bookings of those futsals without any conflicting bookings between the two futsals. For example, if there is a booking for 1pm-2pm for a 5-a-side game, that time slot should not be available for the 7-a-side court and vice versa. If one booking is made for 1pm-2pm for a 7-a-side game, both courts for 5-a-side should be blocked.

**Decisions:** Court parent/child tree for the Bhaktapur case. Full scope including player
self-booking. No pricing in F02. Swimming pool listed but `is_bookable = false`.

| Surface | Status | What shipped |
|---|---|---|
| backend | `[x]` | Sport, extended Venue, OpeningHours, Court tree, Booking, BlockedSlot, conflict engine with row-locking, availability generator, public + player + venue-admin APIs, 50 tests |
| admin | `[x]` | Day schedule grid that names the court holding each slot, walk-in booking, slot blocking, court management with parent picker, booking list with played/no-show/cancel |
| superadmin | `[x]` | Cross-venue table with court, staff, and upcoming-booking counts; includes inactive venues |
| frontend | `[x]` | Venue list with sport filters, venue detail with per-venue OG image and JSON-LD, 14-day slot picker, self-booking, my bookings |

**The rule, as implemented:** a court's booking consumes itself, its ancestors, and its
descendants, but never its siblings. Half A blocks Full Pitch and leaves Half B free;
Full Pitch blocks both halves. Tests in `apps/bookings/tests.py` state this directly.
