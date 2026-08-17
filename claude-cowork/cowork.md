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

**Phase:** F01 complete. Awaiting go-ahead on F02.

### Done

- [x] Baseline: folders, four apps scaffolded, legacy code archived on `archive/v1`
- [x] Design system locked (Emil craft rules + taste pass); tokens shared across all three UIs
- [x] **F01 Authentication and Authorization** — see `features.md` for the surface breakdown

### Not done

- [ ] F02 Venue and court system, including the Bhaktapur multi-court conflict rule
- [ ] OTP over SMS. `User.phone_verified` exists; no provider wired, nothing sets it
- [ ] Password reset, staff invite flow, RBAC management UI
- [ ] Postgres. Still on sqlite; `DATABASE_URL` is in `.env.example` but unused
- [ ] CI, deployment, `Dockerfile`

### Next step

F02. Note the shape it has to support, from Adamya's brief:

- **Dhanyentari** — one venue, several sports, several courts per sport. Swimming exists
  physically but is out of scope for booking.
- **Prime** — one venue, one court. Must not feel heavier than it is.
- **Bhaktapur** — one physical space bookable as either one 7-a-side court or two 5-a-side
  courts. Booking either child must block the parent, and booking the parent must block both
  children. This is a court-overlap graph, not a flat court list. Design the conflict model
  first; the rest of F02 follows from it.

`apps/venues/models.py` holds a deliberately minimal `Venue` created for F01's RBAC.
F02 extends it rather than replacing it.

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

Tests: `cd backend && python manage.py test apps.accounts` (17 passing).

## Changelog

- **2026-08-17** — F01 shipped across all four surfaces. Design system locked.
- **2026-08-17** — Baseline created. Legacy code archived to `archive/v1`.
