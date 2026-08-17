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
- Backend is source of truth. Admin writes, frontend reads, superadmin oversees.
- `ponytail` mode is active: stdlib/native first, shortest working diff, no speculative
  abstraction. Deliberate shortcuts carry a `ponytail:` comment naming the ceiling.
- Client-side permission checks are UX only. The API re-checks every call.

## Status

**Phase:** F03 complete across all four surfaces. Awaiting F04.

### Done

- [x] Baseline: folders, four apps scaffolded, legacy code archived on `archive/v1`
- [x] Design system locked (Emil craft rules + taste pass); tokens shared across all three UIs
- [x] **F01 Authentication and Authorization** — all four surfaces
- [x] **F02 Venue and court system** — all four surfaces
- [x] **F03 Pricing and payments** — all four surfaces
- [x] Seed data per feature: `manage.py seed`, documented in `claude-cowork/data/`

### Not done

- [ ] OTP over SMS. `User.phone_verified` exists; no provider wired, nothing sets it
- [ ] Password reset, staff invite flow, RBAC management UI
- [ ] Postgres. Still on sqlite; `DATABASE_URL` is in `.env.example` but unused
- [ ] CI, deployment, `Dockerfile`

### Next step

Waiting on F04 in `features.md`.

Known gaps worth closing early:

- No payment gateway, by design. If advances are ever to be collected online rather than
  recorded by staff, that is a real integration (eSewa or Khalti) and its own feature.
- Refunds have no representation. A cancelled booking that was paid leaves the payment
  rows in place; there is no negative entry or refund state.
- Venues have an `image` field driving the OG tag, but nothing uploads one. The venue
  cards fall back to a monogram tile.
- Opening hours can only be edited in the Django admin. There is no UI for them yet,
  and `venue.manage` exists but nothing consumes it.

## Seed data

`python manage.py seed` loads everything; `--only f01` / `--fresh` also work. Idempotent
and refuses to run with `DEBUG=False`. Every seeded account uses `booksal-dev-2026`.

Per-feature data is documented in `claude-cowork/data/`, one file per feature
(`F01-seed-data.md`, `F02-seed-data.md`, `F03-seed-data.md`). Add a new one each time.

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
`payment.record` `pricing.manage`.
Roles: owner (all), manager (all except `payout.view`), staff (bookings, slots, payments).
Platform roles: `player`, `support`, `admin`.

Access token 30 min, refresh 30 days, rotated on every use with the old one blacklisted.

## Local first-run

```bash
# backend
cd backend && python3 -m venv env && source env/bin/activate
pip install -r requirements.txt && cp .env.example .env
python manage.py migrate && python manage.py createsuperuser   # asks for a mobile number
python manage.py runserver

# panels and public site
cd admin && npm install && npm run dev        # :5173
cd superadmin && npm install && npm run dev   # :5174
cd frontend && npm install && npm run dev     # :3000
```

Then load the seed:

```bash
python manage.py seed          # 11 users, 3 venues, 8 courts, 10 priced bookings
```

Tests: `cd backend && python manage.py test` (135 passing).

## Changelog

- **2026-08-17** — F03: added fixed-price rules alongside multiplier surcharges.
- **2026-08-17** — F03: pricing brackets with stacking surcharges, payment ledger, cash-up.
- **2026-08-17** — F02 UIs: admin schedule grid, public booking flow, platform oversight.
- **2026-08-17** — F02 backend: court tree, conflict engine, booking APIs. Per-feature seeds.
- **2026-08-17** — F01 shipped across all four surfaces. Design system locked.
- **2026-08-17** — Baseline created. Legacy code archived to `archive/v1`.
