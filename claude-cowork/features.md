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

## F03 - Pricing and Payment [x] DONE 2026-08-17
### Pricing
Each venue has to manage pricing and payments. Each booking should have it's own dynamic price. Pricing is sometimes structured in brackets. For example, the same court can be booked for Nrs. 1200 in the morning, 1000 in the day, 1500 in the evening and that price can be randomly doubled on a public holiday / saturday. So maybe we should setup a json based pricing table that allows for dynamic pricing to be shown in the website frontend. 
### Payments
There is no way to manage automated paymenet here as we would have to become the payment aggregator for each futsal which is not possible. And there's a weird dynamic - venue owners would love to receive pre payment because last minute cancellations really affect a futsal's income. But players would love to pay at the end of the game. This is because of the loser pays rules in some games and the shared amount collection that is done at the end of the game. A booking is made, player comes, pays and leaves. This cycle continues. 
**Decisions:** Relational `PriceRule` rows rather than a JSON blob. Holiday pricing is a
per-venue section, not a shared national calendar. Payments record amount, method, and who
took them. Optional per-venue advance.

| Surface | Status | What shipped |
|---|---|---|
| backend | `[x]` | `PriceRule` (base brackets + stacking surcharges), per-venue `Holiday`, quote engine, price snapshot on every booking, `Payment` ledger, advance policy, takings and platform revenue endpoints, 51 tests |
| admin | `[x]` | Pricing editor for rates, surcharges and holidays; take-payment dialog with method and advance flag; takings screen with cash-up by method and who still owes; prices on the schedule grid |
| superadmin | `[x]` | Revenue table per venue with booked, collected and outstanding; flags venues taking bookings with no rates set |
| frontend | `[x]` | Price on every slot, holiday-rates badge, total plus advance in the confirm bar, payment status in my bookings |

**How pricing resolves:** three rule kinds.

- **base** sets the hourly rate for a time window.
- **surcharge** multiplies the base and stacks with other surcharges.
- **fixed price** names an exact hourly rate that replaces the base and skips every
  surcharge, for venues that would rather state a number than reason about multiples.

A matching fixed price wins outright. Otherwise the most specific base wins (court beats
venue, holiday beats weekday beats everyday, timed beats all-day), with ties going to the
higher rate so a venue never undercharges by accident.

**Price is frozen at booking time.** Editing a rate never rewrites what someone was quoted.

**Deferred:** no payment gateway, by design. Nothing here moves money; it records what
staff say they took, which is what makes cash-up possible without becoming an aggregator.

## F04 - Superadmin as the only admin surface

Standing instruction, not just a feature: Django admin is not used on this project. The
superadmin panel must be strictly more capable than Django admin, targeting WHMCS-level
control. Bespoke screens per model, not a generic CRUD grid.

Built in phases so partial progress is legible:

**Phase 1 - foundation (backend)** `[x]` done 2026-08-17
- Audit log: who changed what, when, before and after. Every cross-tenant write recorded.
- Impersonation: open a venue's admin panel as its owner. Short-lived, no refresh, audited.
- Support tickets: threaded, from venues and players, with status, assignment, internal notes.
- Venue lifecycle: draft, active, suspended, plus platform commission.

Also shipped in phase 1: **Django admin deleted** (`django.contrib.admin` removed from
`INSTALLED_APPS`, `/admin/` returns 404), plus the People, Support and Activity screens
and an audited "act as this venue" flow with a hard-to-miss banner in the venue panel.

**Phase 2 - bespoke screens, one per model** `[x]` done 2026-08-17
Every model now has a hand-built surface and a cross-venue platform endpoint:

- **Venue control panel** (`/venues/:id`) with tabs for courts, opening hours, pricing,
  holidays, staff and settings. This is where a venue is actually run from.
- **Bookings** across every venue, filterable by venue, status, date and person.
- **Payments** across every venue, with running totals.
- **Sports**, the shared catalogue every venue draws courts from.
- Users, memberships, venues, tickets and the audit log shipped in phase 1.

Opening hours were the urgent one: after Django admin was removed they had no editor
anywhere on the platform.

**Phase 3 - operator workflows** `[x]` done 2026-08-17
- **Refunds** are negative payments on the same booking, so there is one ledger rather
  than two tables to reconcile. Capped at what was actually taken. Venue staff cannot
  issue them; the counter records takings only.
- **Bulk cancel** for bookings, with a single audit row naming the count and reason
  rather than burying the log in one row per booking.
- **Bulk deactivate/restore** for accounts, which refuses to touch the operator running
  it or any other platform admin.
- **Global search** across venues, people, courts, bookings and tickets, because an
  operator on the phone has a name, not an id.

Saved views were dropped as speculative: the filters are already in the URL, so a
browser bookmark does the same job with no code.

**Definition of done:** nothing on this platform is manageable only through Django admin.


## F05 - Futsal Revenue and Platform Revenue Calculation [x] DONE 2026-08-17
The system should automatically calculate how much the venue has to pay the platform. If an order is placed by the venue admin / from the venue admin panel, we will not be taking any commission on the booking. However, if the order is placed from any user / ip that is not from the futsal admin, we will be adding that to their payable. The commission rates should be adjustable, Meaning, each futsal should be able to pay more or less depending on their negotiations. 

**Decisions:** `Booking.source` decides commissionability, because it is set by which
API the booking came through rather than by anything a caller asserts. Rate is a
per-venue percentage, snapshotted on every entry. Cancellation writes a reversing entry.

| Surface | Status | What shipped |
|---|---|---|
| backend | `[x]` | `CommissionEntry` ledger, `Settlement` invoices, per-venue negotiated rate, automatic charge on booking and reversal on cancel, payables, platform summary, rate preview, venue statement, 33 tests |
| superadmin | `[x]` | Billing screen: online-vs-counter split, per-venue payables, rate editing with a 30-day what-if preview, invoice / issue / mark paid / void |
| admin | `[x]` | Platform fees screen for venue owners: their rate, what they owe, and the bookings behind it. Gated on `payout.view`, so managers cannot see it |
| frontend | `[-]` | Players never see commission |

**The rule:** online bookings are charged, counter bookings are not. Rates are snapshotted
per entry, so renegotiating never rewrites what a venue already owed.

**Deferred:** no automatic invoicing schedule, and nothing chases an overdue settlement.

## F06 - Regular Booking Model [x] DONE 2026-08-18
In Some futsals in Nepal, there are regular bookings. For example, I have a regular booking each wednesday on the time - 7pm to 8pm. I would like to implement this system on the platform as well. Let's implement this such that players can make a request to the futsal and the futsal can approve / reject this request.

**Decisions:**
- **Rolling eight weeks.** On approval the next eight weeks are booked as real slots, and
  a nightly job tops it back up, so the regular runs until someone cancels it. Long enough
  that the pitch is visibly theirs, short enough that a year of empty Wednesdays never
  clogs the schedule.
- **A clashing week is skipped and flagged**, to the venue in the panel and the player by
  SMS. A tournament or a closure should not kill a standing arrangement. Skipped weeks are
  recorded rather than retried.
- **Normal price, with an optional negotiated rate** the venue sets on approval. That is
  how Nepali futsals actually deal with regulars, who usually get a discount.
- **Commission on every week.** The regular came through the platform, so each week is an
  `online` booking and earns its fee.
- **Owners and managers only.** A standing rate is a commercial decision, so it sits next
  to pricing rather than with counter staff.

| Surface | Status | What shipped |
|---|---|---|
| backend | `[x]` | RegularBooking and RegularWeek models, request/approve/reject/end, rolling materialiser with clash skipping, negotiated rate, nightly Celery top-up, five notification events, public + venue + platform APIs, 61 tests |
| admin | `[x]` | Regulars screen: approval queue with the player's note, approve at a negotiated rate, week-by-week list with gaps and prices, top up, end, arrange one at the counter |
| frontend | `[x]` | "Every week?" beside any slot on a venue page, `/account/regulars` with status, agreed rate, upcoming weeks and the gaps, withdraw or give up |
| superadmin | `[x]` | Every venue's regulars, filter by state, expand to the week list, approve or end directly, both audited |

**A regular holds no time by itself.** Every week is an ordinary Booking, so the conflict
engine remains the only authority and a regular cannot jump a player who booked first.

**Eight weeks is one text, not eight.** `create_booking` grew a `send_confirmation` flag;
each week still gets its own reminder before kick-off. Ending one is the same in reverse
via `Booking.cancel(notify=False)`.

**A negotiated rate short-circuits the pricing engine** through a new `price_override` on
`create_booking`, applied before the advance and the commission so both follow the price
actually charged.

**Deferred:** retrying a skipped week if the clash later clears, fortnightly or monthly
cadences, and a fixed end date (a regular runs until someone stops it).

## F07 — Automated Notifications & Reminders [x] DONE 2026-08-17
SMS or push alerts for booking confirmations, pre-game reminders, cancellation notices, and approval statuses for regular booking requests.

**Decisions:** Pluggable SMS backend (console in dev, Sparrow SMS for Nepal), chosen by an
env var. Channel-agnostic core, SMS the only channel for now since there is no mobile app.
Celery plus Redis for scheduling. Phone verification (OTP) finished in the same pass, since
F01 deferred it waiting on exactly this delivery layer.

**Note on scope:** the brief mentions "approval statuses for regular booking requests",
which is F06 and does not exist yet. The event names are defined and templates seeded so
F06 only has to call `notify()`; nothing emits them today.

| Surface | Status | What shipped |
|---|---|---|
| backend | `[x]` | Pluggable SMS backends (console/locmem/Sparrow), editable templates, notification ledger with delivery status, Celery worker plus a two-minute sweeper for scheduled reminders, hooks on booking/cancel/payment, OTP request and verify, 34 tests |
| superadmin | `[x]` | Messaging screen: delivery log with filters and resend, template editor with placeholder chips, per-venue notification settings on the venue page |
| admin | `[-]` | Venue notification settings are managed from the platform panel |
| frontend | `[x]` | Verification step after signup, standalone verify page, resend, and a skip that does not block using the site |

**Reminders are stored, not queued.** Each has a `scheduled_for` and is swept by beat every
two minutes. A booking two weeks out would otherwise sit in a broker queue where it cannot
be inspected, edited or cancelled.

**Cancelling a booking cancels its pending reminder.** A reminder for a game that is not
happening is worse than no reminder.

**Deferred:** push notifications (no mobile app yet), and the three `regular.*` events,
whose templates ship but which only F06 will emit.

## F08 — Tournament and League Management [x] DONE 2026-08-17
A module for venues to schedule and manage local tournaments, including bracket generation, team registrations, and entry fee tracking.

**Decisions:**
- **Formats:** single-elimination knockout, round-robin league, and groups then knockout
  (added 2026-08-18, see below).
- **Court time:** fixtures hold real court time through the existing conflict engine, so
  nobody can book a pitch mid-tournament. Respects the court tree.
- **Entry fees:** reuse F03's payment ledger, with **no platform commission**, because the
  venue organised the tournament rather than the platform sending it.
- **Registration:** players enter from the public site, staff can add walk-up teams, and
  every public entry needs venue approval.
- **Teams:** name plus captain contact required, roster optional free text.
- **Scheduling:** fixtures auto-propose onto free slots from opening hours, then staff can
  edit any of them.
- **Seeding:** registration order by default, reorderable before generating. Byes to the
  top seeds.

| Surface | Status | What shipped |
|---|---|---|
| backend | `[x]` | Tournament/Team/Match models, knockout bracket with byes and auto-advance, round-robin via the circle method, court holding through the F02 conflict engine, auto-scheduler, standings, entry fees, public + venue APIs, 64 tests |
| admin | `[x]` | Tournaments screen: create, approve entries, take fees, generate fixtures, auto-schedule onto chosen courts, record results, bracket and league table |
| superadmin | `[x]` | Cross-venue tournament list including drafts, with entry-fee value |
| frontend | `[x]` | Public tournament list, detail page with bracket or table, team entry with venue approval, "your entries" |

**A fixture holds real court time** by creating a Booking, so the conflict engine is the
only authority on whether a pitch is free. Tournaments respect the court tree and get no
privilege over players. Those bookings are `counter` source, so no commission is charged.

**A bye is a walkover, not a pending fixture.** Otherwise a bracket with byes could never
reach "finished".

**Unschedulable matches are counted and surfaced**, never silently dropped.

**Deferred:** third-place playoffs and per-player statistics (the roster is free text by
choice).

### F08b — Groups then knockout [x] DONE 2026-08-18
The World Cup shape: a round-robin group stage, then the qualifiers into a bracket.

**Decisions:**
- **Random draw.** Teams are shuffled and dealt into groups. Seeding pots would keep the
  strong sides apart, but an open draw is better for a local competition. Staff can move a
  team and redraw.
- **Top N per group, set by staff.** Default two. No best-third-placed rule, so the number
  of qualifiers is always `groups × N`.
- **Goal difference first**, then goals scored, then name — the same rule the league table
  already used, so one code path serves both.
- **Staff press a button** to draw the bracket, once every group match is played. Not
  automatic on the last result, so a mistyped score can be fixed before the bracket locks
  in and starts holding courts.

| Surface | Status | What shipped |
|---|---|---|
| backend | `[x]` | Group model, random draw, parallel group matchdays, per-group tables, qualifier seeding that keeps group rivals apart, `generate-knockout` action, 24 tests |
| admin | `[x]` | Format picker, group and qualifier counts, group tables with the qualifying places marked, "Draw the knockout" once the groups are done |
| frontend | `[x]` | Public group tables, group matches by matchday, then the bracket |
| superadmin | `[x]` | Format and group shape on the cross-venue list |

**Group matchdays and bracket rounds share one numbering.** Groups take rounds 1..N and
the bracket carries on from N+1, so the competition reads straight through and the existing
`(tournament, round, order)` uniqueness still holds.

**A group match may be drawn; a knockout tie may not.** That is now decided per match by
whether it has a group, not by the tournament format.

**Group winners never meet their own group in round one.** The winners-then-runners-up
ordering handles a full bracket; a bracket padded with byes gets a repair pass that swaps
away sides.

**A finished group stage does not finish the tournament**, because the bracket has not been
drawn yet.

**Deferred:** best-third-placed qualification, seeded pots, and head-to-head tiebreaks.

## F09 — Player Matchmaking (Free Agent Board) [x] DONE 2026-08-18
A system allowing incomplete teams to broadcast that they need extra players, or solo players to find and join open games.

**Decisions:**
- **Standalone posts**, not tied to a booking. A listing names a venue or an area for
  discovery, but reserves nothing. *Consequence to watch:* a host can advertise a slot
  they never booked, and nothing here will catch it.
- **Join policy is per listing.** The host picks instant (first come, first served) or
  approval when posting.
- **Host's phone is on the listing**, so people can actually arrange the game. Shown to
  signed-in users only, so numbers are not scraped or indexed. Say the word if you want
  it fully public.
- **Free agent profiles**: solo players advertise availability so hosts can find them.
- Listings close themselves once their kick-off time passes.

| Surface | Status | What shipped |
|---|---|---|
| backend | `[x]` | GameListing / GameJoin / FreeAgent models, per-listing join policy, race-safe joining, six notification events, Celery sweep for expiry, public + platform APIs, 50 tests |
| superadmin | `[x]` | Player board: every listing including expired and closed, joins per game, free agent register, audited takedown |
| admin | `[-]` | A standalone post reserves nothing, so there is nothing for a venue to manage |
| frontend | `[x]` | `/games` board with games and free-agent tabs, post-a-game sheet, join or request to join, host approve/decline, `/account/free-agent` profile |

**A listing reserves nothing.** It is a noticeboard post, so the conflict engine never sees
it and a host can advertise a slot they never booked.

**Pending never holds a spot.** Only an accepted join counts, and the spot count is re-read
at join time so two people cannot take the same last place.

**Expiry is swept, not computed on read**, so a request arriving a second after kick-off
cannot join a stale row.

**Deferred:** in-app chat (numbers are the point here), skill ratings, and recurring
"same crowd every Friday" groups.

## F10 — Equipment Rental and Add-ons [x] DONE 2026-08-18
An extension of the booking/pricing flow that lets players reserve bibs, futsal boots, or pre-order water and beverages.

**Decisions:**
- **Catalogue, not inventory.** Ordering checks no stock. *Consequence to watch:* a venue
  can promise twelve bibs to two games at seven o'clock and only find out at the counter.
  Marked with a `ponytail:` comment naming the upgrade path.
- **One item kind.** No rental/consumable split, since without stock tracking there would
  be no behavioural difference between them.
- **Per unit, charged once per booking.** A set of bibs costs the same for a one-hour game
  as a two-hour one.
- **No commission on extras.** Booksal sent the booking; the kit and drinks are the venue's
  own trade. Nothing in billing changed — it reads `booking.price`, and add-ons were kept
  out of it.
- **The catalogue sits behind `pricing.manage`**, because an add-on price is a price. Staff
  cannot set them, but can add extras to a booking with `booking.create`.

| Surface | Status | What shipped |
|---|---|---|
| backend | `[x]` | AddOn catalogue per venue with optional sport filter, BookingAddOn lines with snapshotted name and price, one `set_order` used by every caller, order at booking time or after, cash-up split, platform sales report, 59 tests |
| admin | `[x]` | Extras screen to manage the catalogue with retire-not-delete, an Extras stepper on any booking at the counter, add-ons broken out in Bookings and Takings |
| frontend | `[x]` | "Add bibs, water or kit" in the confirm bar with a live total, sport-filtered, order shown on `/account/bookings` |
| superadmin | `[x]` | Every venue's catalogue with full CRUD, a Sales tab per venue, edits audited |

**`booking.price` stays court time only.** `addons_total` and `total_due` sit beside it;
`balance` and `payment_status` follow `total_due` so the counter collects the whole bill,
while commission keeps reading `price`.

**Prices and names are frozen on the line**, like the booking's own price. Repricing an
item never rewrites an old bill, which is also why a sold item is retired rather than
deleted.

**Sport-specific items only appear on their own sport**, so a badminton booking is never
offered futsal bibs.

**Ordering replaces, never appends.** The picker and the counter both send the basket they
believe is current, so a retry cannot double an order.

**Deferred:** stock tracking, hourly-charged items, and consumables that decrement a
running total.

## F11 — Waitlist System [x] DONE 2026-08-18
A queue for popular time slots that automatically notifies interested players if an existing booking is canceled.

**Decisions:**
- **Everyone is told at once, first to book wins.** An exclusive claim window per waiter
  would be fairer but needs a timer, a claim state machine, and a rule for people who
  ignore the text. First-come fills the slot fastest.
- **An entry reserves nothing** and gives nobody priority. It is a standing request to be
  told.
- **The court tree applies**, so cancelling a 7-a-side tells the people waiting on its
  halves.
- **No false alarms**: the slot is re-checked as genuinely free before anyone is texted.
- **Entries expire** once the slot starts, swept every ten minutes.

| Surface | Status | What shipped |
|---|---|---|
| backend | `[x]` | WaitlistEntry, join/leave, `slot_freed` hooked into every cancel path, auto-close on booking, Celery expiry sweep, demand ranking, two notification events, 25 tests |
| frontend | `[x]` | "Tell me if it frees" on any taken slot, own queue via the API |
| admin | `[x]` | Waitlist screen with a Most wanted demand ranking and everyone currently waiting |
| superadmin | `[x]` | Every venue's queue, filter by state, conversion count, audited removal |

**Queueing for a free slot is refused.** Telling someone to just book it is more useful
than a queue of one.

**Booking closes only your own entry.** Somebody else winning the race leaves you on the
list for the next cancellation.

**Deferred:** exclusive claim windows, queueing for "any slot that evening" rather than one
exact window, and a cap on queue length.

## F12 — Venue Reviews and Ratings [x] DONE 2026-08-18
A post-game prompt for players to rate the court quality, lighting, and amenities to help drive platform discovery.

**Decisions:**
- **A review has to be earned**: your own booking, played, not cancelled, not already
  rated. One review per game, enforced by a one-to-one on the booking.
- **A venue cannot hide its own bad review.** Hiding is the platform's power alone and is
  audited. A venue that could bury criticism would make every good review worthless.
- **The venue gets one public reply**, not a thread.
- **Ratings are computed on read**, never stored, so hiding one moves the average at once.
- **Only a first name is shown.** A full name against a complaint is more exposure than
  someone signed up for.
- **Prompted for 30 days** after a game, then it drops off the list.

| Surface | Status | What shipped |
|---|---|---|
| backend | `[x]` | Review with overall plus court/lighting/facilities scores, earned-review enforcement, computed venue rating on the venue list and detail, venue reply, platform hide/publish/delete with audit, 27 tests |
| frontend | `[x]` | Star rating on venue cards, review section with aspect averages and venue replies, post-game *How was it?* prompt with star pickers |
| admin | `[x]` | Averages, every review, reply dialog, and a plain statement of why there is no hide button |
| superadmin | `[x]` | Every review, filter to two stars or less, hide with reason and republish, both audited |

**Deferred:** photos on reviews, helpfulness voting, and replying to a reply.

## F13 — Venue Analytics Dashboard [x] DONE 2026-08-18
Visual reporting for venue owners to track peak booking times, historical revenue trends, and identify their most loyal players.

**Decisions:**
- **No models.** Every figure is derived at read time from bookings, payments, add-ons and
  reviews. A stored report can drift from the ledger it describes; a computed one cannot.
- **A no-show is not a cancellation.** The pitch was held, so it counts as played and is
  reported separately.
- **Walk-ins are excluded from the loyal list** — a booking with no account has nobody to
  thank.
- **The window is clamped to 7–365 days**, because an unbounded one would let anyone with
  the permission scan the whole table.
- **Behind `analytics.view`**, which already existed and is owner/manager by default.

| Surface | Status | What shipped |
|---|---|---|
| backend | `[x]` | Headline figures, weekday × hour peak grid, 12-week revenue trend, loyal players, court use, platform-wide overview, 25 tests |
| admin | `[x]` | Dashboard with a selectable window, shaded heat grid naming the busiest slot, weekly revenue bars, loyal players and court use |
| superadmin | `[x]` | Every venue side by side, with cancellation rate and share-booked-through-Booksal flagged |
| frontend | `[-]` | Reporting is for venues and operators, not players |

**Cancellation rate is `cancelled / (played + cancelled)`** — the rate a venue actually
feels, not a share of all rows.

**Via Booksal** is the share of games with `source=online`. It is on the platform view too,
because it is the number that justifies the commission.

**Deferred:** CSV export, comparison against the previous period, and per-sport breakdowns.

## F14 — Split Payment Calculator [x] DONE 2026-08-18
Since players often pool money at the venue, a quick POS calculator for venue staff to split the final bill evenly among players or handle "loser pays" dynamics.

**Decisions:**
- **No new model.** A split is several ordinary `Payment` rows, so cash-up, balance and
  payment status keep working untouched. A second money table would need reconciling
  against the first.
- **Whole rupees, remainder on the first payer.** Nobody carries paisa, and "one of you
  pays two more" is easier to say than seven different numbers.
- **The parts always sum to the total**, checked by a property test across many totals and
  splits. A till short by a rupee a night is a real problem.
- **It splits the balance, not the price**, so advances are deducted and add-ons included.
- **No separate loser-pays mode.** The preview fills in an even split and any amount can be
  edited; uneven is just uneven.
- **The server does the arithmetic**, so rounding has one implementation.
- **No SMS.** Everyone is at the counter.

| Surface | Status | What shipped |
|---|---|---|
| backend | `[x]` | `even_split` with exact-sum rounding, preview over the outstanding balance, atomic multi-payment recording with per-part name and method, 27 tests |
| admin | `[x]` | Split dialog on any booking with a balance: ways stepper, editable parts, per-part name and method, running tally flagging short or over |
| frontend | `[-]` | A counter tool; players do not split their own bill in the app |
| superadmin | `[-]` | The resulting payments already appear in the platform payment screens |

**Written in one transaction.** Half a split recorded is worse than none, because the
counter would then have to work out who had already paid.

**Deferred:** saving a split for later, per-player balances across games, and splitting by
percentage rather than amount.

## F15 — Blacklisting and Player Penalties [x] DONE 2026-08-19
A system for venues to flag or temporarily ban phone numbers that frequently no-show or damage property.

**Decisions:**
- **Keyed on the phone number, not the account.** A no-show who opens a new account is the
  same person, and walk-in bookings have a number but no account at all.
- **A venue's ban applies at that venue only.** One venue's dispute is not grounds for
  locking somebody out of every pitch in the valley. Only an operator can ban platform-wide,
  and it is audited.
- **A flag never blocks**, it is a note staff see. A ban refuses the booking.
- **Bans ask for an end date.** A permanent ban should be a decision, not what happens when
  a field is left blank.
- **Enforced inside `create_booking`**, so the counter, the public site and the seed all
  behave identically — there is no path around it.
- **New permission `conduct.manage`** for owners and managers. Staff cannot ban anyone but
  can check a number before a walk-in, under `booking.create`.

| Surface | Status | What shipped |
|---|---|---|
| backend | `[x]` | ConductRecord with flag/ban, venue and platform scope, expiry and lifting, enforcement in the booking path, no-show tallies, number check for the counter, 32 tests |
| admin | `[x]` | Problem numbers screen led by *Kept not turning up* with evidence and a pre-filled Flag button; in-force list showing which records the venue may lift |
| superadmin | `[x]` | Every record, scope filter, platform-wide bans, lifting, all audited |
| frontend | `[-]` | A banned number is simply refused at booking; nothing is exposed to players |

**A venue can see a platform-wide record but cannot lift it** — it should know why a number
is blocked, and the API says to contact support.

**Evidence, not memory.** The screen leads with numbers that have three or more no-shows at
that venue, so flagging starts from the record rather than from recall.

**Deferred:** automatic bans on a no-show threshold, appeals, and a player-facing view of
their own standing.