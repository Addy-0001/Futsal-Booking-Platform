# F14 Seed Data — Split Payment Calculator

**No seed and no models.** A split is several ordinary `Payment` rows against one booking,
so F03's seeded payments already exercise the ledger it writes into.

## Why no new model

Money already has a ledger. A second table for splits would need reconciling against the
first, and cash-up, balance and payment status would each have to learn about both. Writing
several `Payment` rows instead means every one of those keeps working untouched.

The only thing that genuinely needed writing is the arithmetic.

## The arithmetic

`even_split(total, ways)` returns whole-rupee parts that **always add back to the total**.
Nobody in a Nepali futsal carries paisa, and a till that goes short by a rupee a night is a
real problem.

Rs. 1,500 between 7:

```
216  214  214  214  214  214  214   → 1500
```

The remainder is loaded onto the **first** part. Somebody has to carry the odd rupees, and
"one of you pays two more" is easier to say at a counter than seven different numbers.

A property test checks this across a range of totals and 2–11 ways: the parts always sum
exactly.

## It splits what is owed, not the price

The preview divides `booking.balance`, so an advance already taken is deducted first and
add-ons are included. Split a Rs. 1,500 booking with Rs. 500 already paid and Rs. 10 of
water, and you are splitting Rs. 1,200.

## Loser pays

There is no separate mode for it. The preview fills in an even split, and any amount can be
edited before recording — one player covering Rs. 1,000 of a Rs. 1,500 bill is just two
uneven parts. The dialog shows a running tally and flags short or over.

Each part can use its own method, because in practice one person pays cash and another
sends eSewa.

## One transaction, no texts

The whole split is written in one transaction: half a split recorded is worse than none,
because the counter would then have to work out who had already paid.

It deliberately sends **no SMS**. Everyone is standing at the counter; one text per payer
would be several messages about one game.

## What to try

- Venue panel → **Bookings** → **Split** on anything with a balance.
- Set it to 7 and watch the first part carry the odd rupees.
- Rename the parts: cash-up then shows who paid what.
- Change one part to eSewa and another to cash, then record: both land in the by-method
  breakdown on **Takings**.
- Edit one amount up and another down for a loser-pays game. The tally warns until it
  balances, but it will still record — the counter is allowed to take a part payment.
- Set a part to zero: refused, and nothing at all is recorded.
