# Booksal — Cowork Progress Tracker

Single source of truth for session state. Read this first every session.

## Project

Multi-venue sports booking platform. Any court sport (futsal, basketball, badminton, tennis, cricket nets).
One centralized DB, four surfaces:

| Surface | Stack | Dir | Dev port | Domain |
|---|---|---|---|---|
| Backend API | Django 5.2 + DRF + SimpleJWT | `backend/` | 8000 | api.booksal.app |
| Venue admin | Vue 3 + Vite + Pinia | `admin/` | 5173 | admin.booksal.app |
| Platform admin | Vue 3 + Vite + Pinia | `superadmin/` | 5174 | platform.booksal.app |
| Public site | Nuxt 4 (SSR, SEO/OG) | `frontend/` | 3000 | booksal.app |

Docs for end users live in `documentation/`.

## Conventions

- One feature at a time, implemented across all four surfaces before moving on.
- Every feature is a row in `features.md`. Mark it done there when all surfaces are green.
- Backend is source of truth. Admin writes, frontend reads, superadmin oversees.
- `ponytail` mode is active: stdlib/native first, shortest working diff, no speculative abstraction.
- Deliberate shortcuts get a `ponytail:` comment naming the ceiling and upgrade path.

## Status

**Phase:** 0 — baseline scaffolding

### Done

- [x] Wiped legacy folders (archived on git branch `archive/v1`, commit `47bf0f6`)
- [x] New folder structure: `claude-cowork/ backend/ admin/ superadmin/ frontend/ documentation/`
- [x] Django project scaffolded — DRF, SimpleJWT, CORS, dotenv, `manage.py check` passes
- [x] Vue admin scaffolded (Vite 8, Vue 3.5, Router 5, Pinia 4, ESLint + Prettier)
- [x] Vue superadmin scaffolded (same stack)
- [x] Nuxt 4 frontend scaffolded (minimal, runtimeConfig wired to API base)
- [x] Trackers created: `cowork.md`, `features.md`

### Not done

- [ ] `features.md` is empty — awaiting the feature list from Adamya
- [ ] Design system / theme not set (blocked on `emil-design-eng` + `design-taste-frontend` passes)
- [ ] No models, no auth, no endpoints yet
- [ ] `npm install` not run in `admin/ superadmin/ frontend/` (run locally on macOS)
- [ ] Python venv not created in `backend/` (sandbox is Linux; create locally)

### Next step

Adamya fills `claude-cowork/features.md`. Then: run the design skills to lock the
theme before writing any UI, and pick feature #1.

## Local first-run

```bash
# backend
cd backend && python3 -m venv env && source env/bin/activate
pip install -r requirements.txt && cp .env.example .env
python manage.py migrate && python manage.py runserver

# admin / superadmin / frontend
cd admin && npm install && npm run dev        # :5173
cd superadmin && npm install && npm run dev   # :5174
cd frontend && npm install && npm run dev     # :3000
```

## Changelog

- **2026-08-17** — Baseline created. Legacy code archived to `archive/v1`.
