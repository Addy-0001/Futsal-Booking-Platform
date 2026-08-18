# Booksal — Cowork Progress Tracker

Single source of truth for session state. Read this first every session.

## Project

Multi-venue sports booking platform. Any court sport (futsal, basketball, badminton, tennis).
One centralized DB, four surfaces:

| Surface | Stack | Dir | Dev port | Domain |
|---|---|---|---|---|
| Backend API | Django 5.2 + DRF + SimpleJWT | `backend/` | 8000 | api.booksal.app |
| Venue admin | Vue 3 + Vite + Pinia | `admin/` | 5173 | admin.booksal.app |
| Platform admin | Vue 3 + Vite + Pinia | `superadmin/` | 5174 | platform.booksal.app |
| Public site | Nuxt 4 (SSR, SEO/OG) | `frontend/` | 3000 | booksal.app |

Design system: `claude-cowork/design-system.md`, tokens in `claude-cowork/design/tokens.css`
(copied into each app; edit the source then re-copy).

## Conventions

- One feature at a time, across all four surfaces, then marked done in `features.md`.
- Backend is source of truth. Admin writes, frontend reads, superadmin governs.
- `ponytail` mode is active: stdlib/native first, shortest working diff, no speculative
  abstraction. Deliberate shortcuts carry a `ponytail:` comment naming the ceiling.
- Client-side permission checks are UX only. The API re-checks every call.

### Standing instruction: the superadmin panel replaces Django admin

**Django admin is not used on this project.** `superadmin/` is the only administrative
surface, and it must be strictly more capable than Django admin ever was. The target is
WHMCS-for-WHM/cPanel: a platform operator can do anything and everything from this panel.

Practically, for every feature from here on:

- Ship the superadmin management surface **in the same pass** as the backend, not later.
- When adding a model, ask: can a platform admin create, edit, and delete this from the
  superadmin panel? If the only answer is "in Django admin", the feature is not done.
- Anything a venue owner can do at their venue, a platform admin can do on their behalf.
- Destructive and cross-tenant actions are audited, because one operator acting on
  someone else's venue is exactly what needs a paper trail.

## Status

**Phase:** F01-F15 all complete. The written backlog is finished.

### Done

- [x] Baseline: folders, four apps scaffolded, legacy code archived on `archive/v1`
- [x] Design system locked (Emil craft rules + taste pass); tokens shared across all three UIs
- [x] **F01 Authentication and Authorization** — all four surfaces
- [x] **F02 Venue and court system** — all four surfaces
- [x] **F03 Pricing and payments** — all four surfaces
- [x] **F04 Superadmin as the only admin surface** — audit log, impersonation, tickets,
      venue lifecycle, a bespoke screen for every model, refunds, bulk actions and
      global search. **Django admin removed entirely.**
- [x] **F05 Commission and settlements** — per-venue negotiated rates, automatic ledger,
      invoices, venue-facing statement
- [x] **F06 Regular bookings** — standing weekly slots, venue approval, rolling eight-week
      horizon, negotiated rates, skipped weeks flagged
- [x] **F07 Notifications and phone verification** — SMS with pluggable providers,
      editable templates, scheduled reminders, OTP
- [x] **F08 Tournaments and leagues** — knockout brackets, round-robin leagues, groups
      then knockout, fixtures that hold real court time, entry fees
- [x] **F09 Player board** — open-game listings, instant or approval joining, free agent
      profiles, contact numbers behind sign-in
- [x] **F10 Equipment and add-ons** — per-venue catalogue, ordered with a booking or at
      the counter, outside the commission base
- [x] **F11 Waitlist** — queue on a taken slot, everyone told when it frees, first to
      book wins
- [x] **F12 Reviews and ratings** — earned reviews on played games, computed venue rating,
      venue replies, platform-only moderation
- [x] **F13 Analytics** — peak-time grid, revenue trend, loyal players, court use, all
      computed at read time
- [x] **F14 Split payments** — counter tool splitting a bill into several payment rows,
      exact-sum rounding
- [x] **F15 Blacklisting** — flags and bans on a phone number, venue-scoped by default,
      enforced in the booking path
- [x] Seed data per feature: `manage.py seed`, documented in `claude-cowork/data/`

### Not done

- [ ] Password reset, staff invite flow, RBAC management UI
- [ ] Postgres. Still on sqlite; `DATABASE_URL` is in `.env.example` but unused
- [ ] CI, deployment, `Dockerfile`

### Next step

**Every feature in `features.md` is built.** Write a new one and it gets picked up next.

The gaps below are now the most valuable work left, roughly in order:

Known gaps worth closing early:

- No payment gateway, by design. If advances are ever to be collected online rather than
  recorded by staff, that is a real integration (eSewa or Khalti) and its own feature.
- Venues have an `image` field driving the OG tag, but nothing uploads one. The venue
  cards fall back to a monogram tile.
- Opening hours are editable from the platform panel but not by venue owners themselves;
  `venue.manage` still has no consumer in the venue admin panel.
- A refund records that money went back. Nothing checks it actually did, and a cancelled
  booking does not prompt for one.

## Seed data

`python manage.py seed` loads everything; `--only f01` / `--fresh` also work. Idempotent
and refuses to run with `DEBUG=False`. Every seeded account uses `booksal-dev-2026`.

Per-feature data is documented in `claude-cowork/data/`, one file per feature
(`F01`, `F02`, `F03`, `F05`, `F06`, `F07`, `F08`, `F09`, `F10`, `F11`, `F12`, `F13`, `F14`, `F15`). Add a new one each time.

## Venue and booking reference

```
GET  /api/sports/
GET  /api/venues/                          ?city= &sport= &q=
GET  /api/venues/{slug}/                   courts + opening hours
GET  /api/venues/{slug}/availability/      ?date=YYYY-MM-DD &court= &sport=

GET  /api/bookings/                        my bookings, ?when=upcoming|past
POST /api/bookings/                        court, start_at, end_at
POST /api/bookings/{id}/cancel/

GET  /api/admin/venues/{id}/bookings/      ?date= &court= &include_cancelled=
POST /api/admin/venues/{id}/bookings/      + guest_name, guest_phone for walk-ins
POST /api/admin/venues/{id}/bookings/{id}/cancel/
POST /api/admin/venues/{id}/bookings/{id}/status/
GET  /api/admin/venues/{id}/courts/        court.manage
GET  /api/admin/venues/{id}/blocks/        slot.manage
```

## Pricing and payments

```
POST /api/quote/                          court, start_at, end_at -> amount + advance
GET  /api/admin/venues/{id}/price-rules/  pricing.manage
GET  /api/admin/venues/{id}/holidays/     pricing.manage
GET  /api/admin/venues/{id}/payments/     payment.record, ?date= &booking=
GET  /api/admin/venues/{id}/takings/      payment.record, ?date=
GET  /api/platform/revenue/               platform admin
```

Three rule kinds: `base` (hourly rate for a window), `surcharge` (multiplies the base,
stacks), `override` (fixed hourly rate that replaces the base and skips all surcharges).
A matching override wins outright; otherwise the most specific base wins, ties go to the
higher rate. Availability carries a `price` per slot.
Booking price is snapshotted at creation and never recomputed.

New permission codes: `payment.record` (owner, manager, staff), `pricing.manage`
(owner, manager).

Court trees: a booking consumes its court, that court's ancestors, and its descendants.
Never its siblings. All conflict decisions route through `apps/bookings/services.py`, so
the admin grid, the public picker, and the seed all agree.

## Platform operations

```
GET  /api/platform/users/                 full CRUD, ?q= &role= &venue= &active=
POST /api/platform/users/{id}/set-password/
GET  /api/platform/memberships/           venue staff and roles
GET  /api/platform/venues-manage/         venue CRUD + lifecycle
POST /api/platform/venues-manage/{id}/activate/
POST /api/platform/venues-manage/{id}/assign-owner/   phone, full_name
POST /api/platform/impersonate/           user or venue, reason
GET  /api/platform/audit/                 read-only, ?venue= &actor= &action=
GET  /api/tickets/                        operators see all, others see their own
POST /api/tickets/{id}/reply/             is_internal for operator-only notes

GET  /api/platform/sports/                shared catalogue, CRUD
GET  /api/platform/courts/                ?venue=
GET  /api/platform/hours/                 ?venue=  (the only opening-hours editor)
GET  /api/platform/bookings/              ?venue= &date= &status= &q=
POST /api/platform/bookings/bulk-cancel/  ids, reason
GET  /api/platform/blocks/                ?venue=
GET  /api/platform/price-rules/           ?venue=
GET  /api/platform/holidays/              ?venue=
GET  /api/platform/payments/              ?venue= &date= &method= &refunds=
GET  /api/platform/payments/summary/      taken, refunded, net
POST /api/platform/users-bulk/            ids, activate
GET  /api/platform/search/?q=             venues, people, courts, bookings, tickets
```

A **refund is a negative payment** on the same booking, capped at what was taken. One
ledger, so `amount_paid` and `payment_status` stay correct with no special cases. The
venue-scoped payment endpoint still rejects negatives: refunds are a platform action.

Deleting a user or venue **deactivates** rather than destroys, because both own
bookings and money. Every platform write lands in the audit log with a field-level diff.

Impersonation issues a 30-minute access token and **no refresh token**, so the session
expires on its own. It authenticates as the target user, so it carries their permissions
and not the operator's: an impersonated session gets 403 on `/api/platform/*`. Actions
taken while impersonating record `actor` as the venue user and `on_behalf_of` as the
operator, so the trail always names who really did it.

## Commission and settlements

```
GET  /api/platform/payables/              what each venue owes
GET  /api/platform/commission-summary/    online vs counter split, ?from= &to=
GET  /api/platform/commission/            the ledger, ?venue= &unsettled= &reason=
POST /api/platform/commission/            manual adjustment only
GET  /api/platform/settlements/           invoices, ?venue= &status=
POST /api/platform/settlements/{id}/issue|mark-paid|void/
GET  /api/platform/venues/{id}/commission-preview/?rate=
GET  /api/admin/venues/{id}/statement/    payout.view, the venue's own view
```

**Commission is charged on `source=online` only.** A booking taken through the venue
admin panel is always `counter` and is never charged. That field is set by which API
the booking came through, so a venue cannot assert its way out of a fee.

Rate and booking value are snapshotted on every entry, so renegotiating a rate never
rewrites history. Cancelling writes a reversing entry rather than deleting the charge.
Creating a settlement claims every uninvoiced entry in its period; voiding releases them.

## Tournaments

```
GET  /api/tournaments/                    public, ?venue= &open=true. Drafts hidden
GET  /api/tournaments/{slug}/             bracket, table, teams (no captain phones)
POST /api/tournaments/{slug}/enter/       signed in; lands pending
GET  /api/tournaments/mine/               a player's own entries

GET  /api/admin/venues/{id}/tournaments/          tournament.manage
POST /api/admin/venues/{id}/tournaments/{id}/generate/
POST /api/admin/venues/{id}/tournaments/{id}/generate-knockout/   groups format only
POST /api/admin/venues/{id}/tournaments/{id}/schedule/    courts, start_day
GET  /api/admin/venues/{id}/tournament-teams/     ?tournament=
POST /api/admin/venues/{id}/tournament-teams/{id}/decide/       accept or reject
POST /api/admin/venues/{id}/tournament-teams/{id}/record-fee/
POST /api/admin/venues/{id}/tournament-matches/{id}/result/
POST /api/admin/venues/{id}/tournament-matches/{id}/move/       court, starts_at
POST /api/admin/venues/{id}/tournament-matches/{id}/release/
```

**A fixture holds court time by creating a real Booking**, so `apps/bookings/services.py`
stays the only authority on availability. Tournaments respect the court tree and cannot
double-book. Those bookings use `source=counter`, so they earn no commission: the venue
organised the event.

New permission code: `tournament.manage` (owner, manager, staff — staff record scores
on the day).

Knockout byes go to the top seeds and are stored as walkovers. Regenerating or deleting
a tournament releases every court it held.

Three formats: `knockout`, `league`, and `groups` (round-robin groups then a bracket).
A groups tournament draws its teams at random into `group_count` groups; the top
`qualifiers_per_group` from each go through. Group matchdays take rounds 1..N and the
bracket carries on from N+1, so the round numbering reads straight through.

`generate/` builds the group stage only. `generate-knockout/` draws the bracket, and is
refused until every group match is played — staff trigger it, so a mistyped score can be
corrected before courts get held. `knockout_ready` on the detail payload says when to
offer it.

Whether a match may be drawn is decided per match by `Match.is_knockout`: a group match
may, a bracket tie may not.

## Conduct: flags and bans

```
GET  /api/admin/venues/{id}/conduct/              conduct.manage; own + platform records
POST /api/admin/venues/{id}/conduct/              venue is forced from the URL
POST /api/admin/venues/{id}/conduct/{id}/lift/    own records only
GET  /api/admin/venues/{id}/conduct/no-shows/     numbers with 3+ no-shows here
GET  /api/admin/venues/{id}/conduct-check/?phone= booking.create; for walk-ins
GET  /api/platform/conduct/                       ?venue= &scope=platform &phone=
POST /api/platform/conduct/                       venue=null bans everywhere; audited
```

Keyed on the **phone number**, so a new account on the same number is still caught and
walk-ins are covered too.

A record with a venue applies there only; `venue=null` applies everywhere and only the
platform can set it. A venue sees platform records but gets a 403 lifting one.

A **flag** never blocks; a **ban** does, enforced in `create_booking` so no caller can
bypass it. Expired and lifted records stop blocking with no sweep.

New permission: `conduct.manage` (owner, manager). Staff check numbers under
`booking.create` but cannot ban.

## Splitting a bill

```
GET  /api/admin/venues/{id}/bookings/{id}/split/?ways=7   payment.record; preview only
POST /api/admin/venues/{id}/bookings/{id}/split/          parts: [{amount, name, method}]
```

**No model.** A split is several `Payment` rows, so cash-up, balance and payment status
need no changes. `apps/pricing/splits.py` holds the arithmetic.

`even_split` returns whole-rupee parts that always sum to the total, with the remainder on
the first payer. It divides `booking.balance`, so advances are deducted and add-ons
included. Uneven amounts are allowed, which is how loser-pays works.

Written in one transaction and sends no SMS: everyone is at the counter.

## Analytics

```
GET  /api/admin/venues/{id}/analytics/?days=30   analytics.view
GET  /api/platform/analytics/?days=30            every venue side by side
```

**No models.** Everything is derived at read time from bookings, payments, add-ons and
reviews, so a report can never drift from the ledger. `days` is clamped to 7-365.

Cancellation rate is `cancelled / (played + cancelled)`. A no-show still held the pitch, so
it counts as played and is reported separately. Walk-ins are excluded from the loyal list.

`online_share` is the share of games with `source=online` — the number that justifies the
commission.

## Reviews

```
GET  /api/reviews/?venue={slug}           public: rating + published reviews
GET  /api/my-reviews/                     own reviews, full CRUD
GET  /api/my-reviews/pending/             played games not yet rated
GET  /api/admin/venues/{id}/reviews/      venue.manage; read + reply only
POST /api/admin/venues/{id}/reviews/{id}/reply/
GET  /api/platform/reviews/               ?status= &venue= &flagged=true
POST /api/platform/reviews/{id}/hide/     reason, audited
POST /api/platform/reviews/{id}/publish/  audited
```

A review requires a played booking of the author's own, one per booking, enforced by a
OneToOne. `venue_rating()` is computed on read and rides along with the venue list, since
it drives discovery.

**A venue cannot hide a review.** It can reply once, in public. Hiding is the platform's
alone and audited, because a venue that could bury criticism would make its good reviews
worthless.

`author_name` is the first name only.

## Waitlist

```
GET  /api/waitlist/                       a player's own, ?open=true
POST /api/waitlist/                       court, start_at, end_at
POST /api/waitlist/{id}/leave/
GET  /api/admin/venues/{id}/waitlist/     booking.view; entries + demand ranking
GET  /api/platform/waitlist/              ?status= &venue=
DELETE /api/platform/waitlist/{id}/       audited
```

An entry reserves nothing. `Booking.cancel()` calls `slot_freed`, which re-checks the slot
is genuinely free and then texts **everyone** waiting on that window across the court
family. First to book wins; no claim windows, no timers.

`create_booking` calls `close_for_booking`, so whoever won the race is off the list.
Somebody else winning leaves your entry open for the next cancellation.

Queueing for a slot that is currently free is refused. Celery sweeps started slots to
`expired` every ten minutes.

## Extras and add-ons

```
GET  /api/venues/{slug}/                  now carries `addons`
GET  /api/courts/{id}/addons/             what this court may be offered
POST /api/addon-quote/                    court, addons -> lines + total, public
POST /api/bookings/                       optional `addons: [{addon, quantity}]`
POST /api/bookings/{id}/addons/           a player changing their own order

GET  /api/admin/venues/{id}/addons/                   pricing.manage, full CRUD
POST /api/admin/venues/{id}/bookings/{id}/addons/     booking.create, counter sales

GET  /api/platform/addons/                every venue, ?venue= &active=
GET  /api/platform/addons/sales/          units and value per venue
```

A catalogue, not an inventory: ordering checks no stock. `max_per_booking` is a per-order
typo guard, nothing more. The `ponytail:` comment on `AddOn` names the upgrade path.

`booking.price` remains court time only, so `apps/billing` needed no change to keep extras
out of the commission base. `addons_total` and `total_due` sit alongside it, and `balance`
and `payment_status` follow `total_due`.

Lines snapshot `name_at_time` and `unit_price`, so repricing never rewrites an old bill.
A sold item is retired rather than deleted, because order lines PROTECT the catalogue row.

`set_order` is the single entry point and **replaces** the order rather than appending, so
a retried request cannot double a basket. Staff may order on a finished game
(`allow_past=True`); a player may not.

Sport-specific items only appear on their own sport. `sport=null` means every sport.

## Regular bookings

```
GET  /api/regulars/                       a player's own standing slots
POST /api/regulars/                       ask for one: court, weekday, start_time, end_time
POST /api/regulars/{id}/cancel/           the player giving it up

GET  /api/admin/venues/{id}/regulars/          regular.manage, ?status= &court=
POST /api/admin/venues/{id}/regulars/          arrange one at the counter, live at once
POST /api/admin/venues/{id}/regulars/{id}/approve/     optional rate
POST /api/admin/venues/{id}/regulars/{id}/reject/      reason
POST /api/admin/venues/{id}/regulars/{id}/end/         frees every future week
POST /api/admin/venues/{id}/regulars/{id}/top-up/      book missing weeks now

GET  /api/platform/regulars/              every venue's, ?status= &venue=
POST /api/platform/regulars/{id}/approve/ audited
POST /api/platform/regulars/{id}/end/     audited
```

**A regular holds no court time itself.** Each week is an ordinary `Booking` linked by a
`RegularWeek` row, so `apps/bookings/services.py` stays the only authority on availability
and a regular cannot jump a player who booked first.

`HORIZON_WEEKS = 8`. Celery beat runs `regulars.extend` daily to top every live regular
back up. Without it a standing slot would quietly run out and go back on sale.

A week the conflict engine refuses becomes a `RegularWeek` with a `skipped_reason` and no
booking. **Skipped weeks are recorded, not retried**: once a player has been told there is
no pitch on the 14th, quietly giving it back is worse.

`rate` is a negotiated per-week price, passed to `create_booking(price_override=...)` so
the advance and the commission follow the price actually charged. Null means normal rates.

Two flags exist for this feature: `create_booking(send_confirmation=False)` and
`Booking.cancel(notify=False)`. Eight weeks should announce themselves once, not eight
times, while each game still gets its reminder.

New permission code: `regular.manage` (owner and manager only — a standing rate is a
commercial decision, like pricing).

## Player board

```
GET  /api/games/                          open listings, ?sport= &venue= &area= &date=
POST /api/games/                          signed in; host is the caller
GET  /api/games/{id}/                     detail; host also sees pending requests
POST /api/games/{id}/join/                instant join, or a request if policy is approval
POST /api/games/{id}/leave/               frees the spot
POST /api/games/{id}/close/               host only
POST /api/games/joins/{id}/decide/        host only: accept or decline
GET  /api/free-agents/                    ?sport= &area=
PUT  /api/free-agents/me/                 own profile, upsert

GET  /api/platform/games/                 everything, including expired and closed
POST /api/platform/games/{id}/takedown/   audited
GET  /api/platform/free-agents/
```

A listing **reserves nothing** — it names a venue or an area for discovery, but the
conflict engine never sees it. Deliberate: the alternative was tying every post to a real
booking.

Phone numbers are on listings but only for signed-in users, so the board cannot be
scraped. Only the host sees a joined player's number.

`join_policy` is per listing: `instant` (first come) or `approval` (pending holds no
spot). Celery beat expires started listings every five minutes.

## Notifications

```
POST /api/auth/otp/request/               phone, public, 5/hour
POST /api/auth/otp/verify/                phone, code -> sets phone_verified
GET  /api/platform/templates/             message wording, editable
GET  /api/platform/notifications/         delivery log, ?status= &event= &venue= &phone=
POST /api/platform/notifications/{id}/resend/
```

`SMS_BACKEND` picks the provider: console in dev (logs, sends nothing), locmem in tests,
Sparrow SMS in Nepal. Nothing outside `apps/notifications/backends/` knows how sending works.

Confirmations send immediately; reminders are stored with a `scheduled_for` and swept by
Celery beat every two minutes, so a booking weeks out stays inspectable and cancellable.
Cancelling a booking cancels its pending reminder.

Per venue: `notifications_enabled`, `reminder_hours` (0 disables), `notify_staff_on_booking`.

Development needs no Redis: `CELERY_EAGER` defaults to True and sends run inline. For real:
`celery -A config worker` plus `celery -A config beat`, and set `CELERY_EAGER=False`.

## Auth reference

```
POST /api/auth/register/         phone, password, full_name?, email?  -> user + tokens
POST /api/auth/login/            phone, password                      -> user + tokens
POST /api/auth/refresh/          refresh                              -> rotated pair
POST /api/auth/logout/           refresh                              -> 205, blacklisted
GET  /api/auth/me/                                                    -> user + memberships
POST /api/auth/password/change/  current_password, new_password       -> fresh tokens
```

Per-venue permission codes: `booking.view` `booking.create` `booking.cancel` `slot.manage`
`court.manage` `venue.manage` `staff.manage` `analytics.view` `payout.view`
`payment.record` `pricing.manage` `regular.manage`.
Roles: owner (all), manager (all except `payout.view`), staff (bookings, slots, payments).
Platform roles: `player`, `support`, `admin`.

Access token 30 min, refresh 30 days, rotated on every use with the old one blacklisted.

## Local first-run

```bash
# backend
cd backend && python3 -m venv env && source env/bin/activate
pip install -r requirements.txt && cp .env.example .env
python manage.py migrate
python manage.py seed          # creates the platform admin; there is no createsuperuser
python manage.py runserver

# panels and public site
cd admin && npm install && npm run dev        # :5173
cd superadmin && npm install && npm run dev   # :5174
cd frontend && npm install && npm run dev     # :3000
```

Sign in at :5174 as `9801000001` / `booksal-dev-2026`. There is no `/admin/`.

Tests: `cd backend && python manage.py test --parallel 4` (665 passing; use `--parallel`,
the serial run is slow now).

## Changelog

- **2026-08-19** — F15: blacklisting. Flags and bans on a phone number,
  venue-scoped by default, enforced inside create_booking.
- **2026-08-18** — F14: split payments. Counter tool splitting a bill into several
  payment rows, with rounding that always sums to the total.
- **2026-08-18** — F13: analytics. Peak-time grid, revenue trend, loyal players,
  court use; no models, all computed on read.
- **2026-08-18** — F12: reviews and ratings. Earned on played games, computed
  averages driving discovery, venue replies, platform-only moderation.
- **2026-08-18** — F11: waitlist. Queue on a taken slot; every cancel path tells
  everyone waiting, and the first to book wins.
- **2026-08-18** — F10: equipment and add-ons. Per-venue catalogue, ordered with a
  booking or at the counter, snapshotted prices, never commissioned.
- **2026-08-18** — F06: regular bookings. Standing weekly slots, venue
  approval, a rolling eight-week horizon topped up nightly, negotiated rates.
- **2026-08-18** — F08b: groups then knockout. Random draw, per-group tables, staff-drawn
  bracket seeded so group rivals meet as late as possible.
- **2026-08-18** — F09: player board. Open-game listings that reserve nothing, per-listing
  join policy, free agent profiles, numbers behind sign-in.
- **2026-08-17** — F08: tournaments and leagues, fixtures holding real court time.
- **2026-08-17** — F07: SMS with pluggable backends, editable templates, reminders, OTP.
- **2026-08-17** — F05: commission ledger, invoices, venue statement.
- **2026-08-17** — F04: superadmin becomes the only admin surface; Django admin removed.
- **2026-08-17** — F03: added fixed-price rules alongside multiplier surcharges.
- **2026-08-17** — F03: pricing brackets with stacking surcharges, payment ledger, cash-up.
- **2026-08-17** — F02 UIs: admin schedule grid, public booking flow, platform oversight.
- **2026-08-17** — F02 backend: court tree, conflict engine, booking APIs. Per-feature seeds.
- **2026-08-17** — F01 shipped across all four surfaces. Design system locked.
- **2026-08-17** — Baseline created. Legacy code archived to `archive/v1`.
