# F01 Seed Data — Accounts, Venues, RBAC

Loaded by `python manage.py seed --only f01`. Idempotent, refuses to run with `DEBUG=False`.

**Every account below uses the password `booksal-dev-2026`.**

Sign in with the bare number (`9801000001`); the API normalizes it to E.164.

## Platform staff → superadmin panel (:5174)

| Phone | Name | Platform role | Notes |
|---|---|---|---|
| `9801000001` | Rujal Shrestha | `admin` | Django superuser. Holds every permission at every venue. |
| `9801000002` | Anuska Rai | `support` | Can reach the panel; revenue views stay hidden. |

## Venue staff → admin panel (:5173)

| Phone | Name | Venue | Role | Effective permissions |
|---|---|---|---|---|
| `9841100001` | Deepak Maharjan | Dhanyentari Futsal | owner | All 9 codes |
| `9841100002` | Sanjay Tamang | Dhanyentari Futsal | manager | All except `payout.view` |
| `9841100003` | Nirajan Basnet | Dhanyentari Futsal | staff | Bookings + `slot.manage`, **plus `analytics.view`** granted individually |
| `9851200001` | Kiran Adhikari | Prime Futsal | owner | All 9 codes |
| `9861300001` | Pratik Suwal | Bhaktapur Futsal | owner | All 9 codes |
| `9861300002` | Sanjay Tamang | Bhaktapur Futsal | staff | Bookings + `slot.manage` |

Two rows are deliberately awkward, because these are the cases panels get wrong:

- **Nirajan** carries an `extra_permissions` grant beyond his role, so permission
  overrides are exercised by real data and not only by tests.
- **Sanjay** is a manager at one venue and staff at another. Signing in as him should
  show the venue switcher and change what he can do when he switches.

## Players → public site (:3000)

| Phone | Name | Email |
|---|---|---|
| `9802400001` | Sabin Gurung | sabin.gurung@gmail.com |
| `9802400002` | Prakriti Karki | *(none — email is optional)* |
| `9741500001` | Bibek Thapa | bibek.thapa@gmail.com |

Bibek's number uses a `974` Smart prefix rather than the usual `98x`, so the
validator is exercised across carriers.

## Venues

| Name | Slug | City |
|---|---|---|
| Dhanyentari Futsal | `dhanyentari-futsal` | Kathmandu |
| Prime Futsal | `prime-futsal` | Lalitpur |
| Bhaktapur Futsal | `bhaktapur-futsal` | Bhaktapur |

Courts and sports arrive with F02; see `F02-seed-data.md`.

## Totals

11 users, 3 venues, 6 memberships.

## What to try

- Sign into the admin panel as **Sanjay** (`9841100002`) to see the venue switcher.
- Sign into the admin panel as **Kiran** (`9851200001`); with one venue, no switcher shows.
- Try a **player** number on the admin panel: it is rejected with "not linked to a venue".
- Try a **venue owner** on the superadmin panel: rejected with "no platform access".
