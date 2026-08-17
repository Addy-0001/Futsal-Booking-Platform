# F02 Seed Data — Sports, Courts, Bookings

Loaded by `python manage.py seed --only f02`. Depends on F01 having run first
(it attaches courts to the venues F01 created). See `F01-seed-data.md` for logins.

Bookings are seeded relative to **today**, so the data stays in the future however
long the project sits idle.

## Sports

| Sport | Default block | Notes |
|---|---|---|
| Futsal | 60 min | |
| Badminton | 60 min | |
| Basketball | 60 min | No courts yet; available for venues to add |
| Cricket Net | 30 min | Shorter block, so slot sizing is exercised |
| Swimming | 60 min | Only used by the non-bookable pool |

## Venues, hours, and courts

### Dhanyentari Futsal — the multi-sport hub

Kathmandu, Chakrapath, Maharajgunj. Open **06:00–21:00** daily.

| Court | Sport | Format | Bookable |
|---|---|---|---|
| Futsal A | Futsal | 5-a-side | yes |
| Futsal B | Futsal | 5-a-side | yes |
| Badminton Court | Badminton | singles | yes |
| Swimming Pool | Swimming | 25m | **no** |

The pool is listed so the venue page can show it, but it never appears in
availability and any booking attempt is refused.

### Prime Futsal — the simple case

Lalitpur, Jhamsikhel. Open **06:00–22:00** daily. One court, `Main Pitch` (5-a-side).
Exists to prove a single-court venue doesn't feel heavier than it is.

### Bhaktapur Futsal — the court tree

Bhaktapur, Sallaghari. Open **06:00–20:00** daily.

```
Full Pitch  (7-a-side)
├── Half A  (5-a-side)
└── Half B  (5-a-side)
```

The rule this encodes:

- Booking **Half A** blocks **Full Pitch**, and leaves **Half B** free.
- Booking **Full Pitch** blocks **both** halves.
- **Half A** and **Half B** never block each other.

## Seeded bookings

Relative to today. `online` means a player booked it; `counter` means venue staff
recorded a walk-in.

| When | Venue | Court | Who | Source |
|---|---|---|---|---|
| +1d 07:00–08:00 | Prime | Main Pitch | Prakriti Karki | online |
| +1d 18:00–19:00 | Dhanyentari | Futsal A | Sabin Gurung | online |
| +1d 18:00–19:00 | Dhanyentari | Futsal B | Milan Shrestha | counter |
| +1d 18:00–19:00 | Bhaktapur | Half A | Sabin Gurung | online |
| +1d 18:00–19:00 | Bhaktapur | Half B | Prakriti Karki | online |
| +1d 19:00–20:00 | Bhaktapur | Full Pitch | Bibek Thapa | online |
| +2d 17:00–18:00 | Bhaktapur | Full Pitch | Rajesh Shakya | counter |
| +2d 19:00–20:00 | Bhaktapur | Half A | Sabin Gurung | online |
| +2d 20:00–21:00 | Prime | Main Pitch | Bibek Thapa | online |
| +3d 16:00–17:00 | Dhanyentari | Badminton Court | Prakriti Karki | online |

Plus one **blocked slot**: Bhaktapur Full Pitch, +2d 06:00–08:00, "Ground maintenance".

Evenings are deliberately busier than mornings, which is how these venues actually fill.

## The rows that prove the engine

Three of the above exist specifically to make the conflict logic visible in the UI:

1. **+1d 18:00, Half A and Half B both booked.** Two simultaneous bookings on the
   same physical pitch. At that hour Full Pitch shows unavailable, held by *both*.
2. **+1d 19:00, Full Pitch booked.** Both halves show unavailable at 19:00, each
   labelled "held by Full Pitch".
3. **+2d 06:00–08:00 blocked.** Half A and Half B show `blocked`, not `booked`, so
   the UI can word it differently.

Guest bookings (Milan Shrestha, Rajesh Shakya) have no user account. They exercise
the walk-in path where a booking belongs to the venue rather than to a player.

## Totals

5 sports, 8 courts, 10 bookings, 1 blocked slot.

## What to try

- Open Bhaktapur on the public site for **+1 day**. 18:00 is gone on Full Pitch,
  and 19:00 is gone on both halves.
- Book **Half B** at +2d 17:00 as a player: refused, because Full Pitch holds it.
- Book **Half B** at +1d 19:00: refused for the same reason.
- Book **Half B** at +2d 19:00: allowed, because only Half A is taken then.
- Try booking the **Swimming Pool**: it never appears as an option, and the API
  refuses it directly.
