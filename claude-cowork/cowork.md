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

**Phase:** F02 backend complete. Three UIs remain.

### Done

- [x] Baseline: folders, four apps scaffolded, legacy code archived on `archive/v1`
- [x] Design system locked (Emil craft rules + taste pass); tokens shared across all three UIs
- [x] **F01 Authentication and Authorization** — all four surfaces
- [x] **F02 backend** — sports, court tree, opening hours, bookings, blocks, conflict engine,
      availability, public + player + venue-admin APIs
- [x] Seed data per feature: `manage.py seed`, documented in `claude-cowork/data/`

### Not done

- [ ] **F02 admin panel** — day schedule grid, create/cancel booking, block slots, courts
- [ ] **F02 public site** — venue list, venue detail with per-venue OG image, slot picker
- [ ] **F02 superadmin** — cross-venue oversight
- [ ] OTP over SMS. `User.phone_verified` exists; no provider wired, nothing sets it
- [ ] Pricing and payments. Deliberately out of F02
- [ ] Password reset, staff invite flow, RBAC management UI
- [ ] Postgres. Still on sqlite; `DATABASE_URL` is in `.env.example` but unused
- [ ] CI, deployment, `Dockerfile`

### Next step

Build the three F02 UIs against the API below. The admin schedule grid is the one that
matters most: it has to show *why* a slot is gone, not just that it is. `day_slots()`
already returns `reason` (`booked` / `blocked` / `past`) and `held_by` (the court in the
family that actually holds the time), so the grid can say "held by Full Pitch" rather
than a bare grey box.

## Seed data

`python manage.py seed` loads everything; `--only f01` / `--fresh` also work. Idempotent
and refuses to run with `DEBUG=False`. Every seeded account uses `booksal-dev-2026`.

Per-feature data is documented in `claude-cowork/data/F01-seed-data.md` and
`F02-seed-data.md`. Add a new one for each feature.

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
`court.manage` `venue.manage` `staff.manage` `analytics.view` `payout.view`.
Roles: owner (all), manager (all except `payout.view`), staff (bookings + slots).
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
python manage.py seed          # 11 users, 3 venues, 8 courts, 10 bookings
```

Tests: `cd backend && python manage.py test` (67 passing).

## Changelog

- **2026-08-17** — F02 backend: court tree, conflict engine, booking APIs. Per-feature seeds.
- **2026-08-17** — F01 shipped across all four surfaces. Design system locked.
- **2026-08-17** — Baseline created. Legacy code archived to `archive/v1`.
