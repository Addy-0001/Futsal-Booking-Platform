# F05 Seed Data — Commission and Settlements

Loaded by `python manage.py seed --only f05`. Depends on F01–F03.
Backfills commission for bookings F02 created, so the ledger matches the database.

## The rule

Commission is charged **only on bookings the platform sent**. A booking taken at the
venue's own counter is their trade and is never charged.

That distinction comes from `Booking.source`, which is set by *which API the booking
came through*, not by anything a caller can assert:

| Source | Set by | Commission |
|---|---|---|
| `online` | the public site | charged |
| `counter` | the venue admin panel | **never charged** |

## Negotiated rates

Each venue pays a different percentage, because each negotiated separately.

| Venue | Rate | Why |
|---|---|---|
| Dhanyentari Futsal | **7.5%** | Busiest venue, so it argued the rate down |
| Bhaktapur Futsal | **10%** | Platform default |
| Prime Futsal | **12%** | Smallest venue, no leverage |

New venues start at `PLATFORM_COMMISSION_PERCENT` (default 10, set in `.env`).

## The ledger, as seeded

| Venue | Online | Counter | Earned | Uninvoiced |
|---|---|---|---|---|
| Bhaktapur Futsal | 4 | 1 | Rs. 610.00 | Rs. 610.00 |
| Dhanyentari Futsal | 2 | 1 | Rs. 202.50 | Rs. 202.50 |
| Prime Futsal | 2 | 0 | Rs. 264.00 | Rs. 0.00 |

Platform-wide: Rs. 11,000 booked online (commissionable) against Rs. 3,700 booked at
counters (free). Rs. 1,076.50 earned, Rs. 812.50 not yet invoiced.

**Prime Futsal is fully settled** — invoiced Rs. 264.00, marked paid with reference
`NIC-4471`. That way the panel shows a finished cycle rather than every venue sitting
in the same state.

## What the ledger records

Every entry snapshots the rate and the booking value at the time it was charged, so
renegotiating a rate never rewrites what a venue already owed.

| Reason | When | Sign |
|---|---|---|
| `booking` | An online booking is created | positive |
| `reversal` | That booking is cancelled | negative |
| `adjustment` | An operator credits or charges manually | either |

A cancellation writes a **reversing entry**, never a deletion, so the ledger still
shows that commission was charged and then returned.

## Settlements

A settlement is an invoice covering a period. Creating one claims every uninvoiced
entry in that window; entries already on another invoice are never pulled twice.
Voiding one releases its entries back to uninvoiced.

Its total is always the sum of its entries and is never typed by hand.

## What to try

- Open **Billing** in the platform panel (`9801000001`). The two headline figures show
  the split: Rs. 11,000 booked online earns commission, Rs. 3,700 booked at counters
  earns nothing.
- Click **Rate** on Bhaktapur and type `15`. The preview shows what the last 30 days
  would have cost at the old and new rate before you commit.
- Click **Invoice** on Bhaktapur, accept the period, and it issues a settlement for
  Rs. 610. The uninvoiced figure drops to zero.
- Sign into the venue panel as **Pratik** (`9861300001`, Bhaktapur owner) and open
  **Platform fees**. He sees his rate, what he owes, and the bookings behind it.
- Sign in as **Sanjay** (`9841100002`, Dhanyentari manager). No Platform fees tab:
  `payout.view` is the one permission a manager does not hold.
- Cancel an online booking and watch the venue's uninvoiced total drop by that
  booking's commission.
