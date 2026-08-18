# F11 Seed Data — Waitlist

Loaded by `python manage.py seed --only f11`. Depends on F01, F02 and F07.

## What an entry is

A **standing request to be told**, not a reservation. An entry holds no court time and
gives nobody priority. When the slot frees up everyone waiting is texted at once and the
first to book gets it.

## Seeded entries

Two players queued on the busiest upcoming slots that F02 already filled. The seed
deliberately queues against **taken** slots, because queueing for a free one is refused —
that refusal is the point of the feature.

The first slot has two people on it and the rest have one, so the venue's **Most wanted**
list has something to rank.

## Why nobody gets a hold

The alternative was an exclusive claim window: tell the first in the queue, give them ten
minutes, then move down the list. That needs a timer per entry, a claim state machine, and
a rule for what happens when somebody ignores the text.

First-come fills the slot fastest and needs none of it. The trade is that being told early
is worth nothing if you are slow to act.

## The court tree still applies

Cancelling the 7-a-side pitch frees the halves underneath it, so anyone waiting on **Half
A** is told too. `open_entries_for` searches the whole court family, exactly like the
conflict engine.

## No false alarms

`slot_freed` re-checks the slot is genuinely free before texting anyone. Cancelling one
booking may leave another, or a maintenance block, still in the way. A text about a slot
that is not actually available is worse than no text.

## Entries close themselves

| Reason | Status |
|---|---|
| You booked the slot | `booked` |
| Somebody else booked it | stays `notified` — you can still catch the next cancellation |
| The slot started | `expired`, swept every ten minutes |
| You changed your mind | `left` |

Booking closes only **your own** entry. A walk-in booked at the counter has no account, so
it closes nobody's.

## What to try

- Open a venue page on a day with bookings. Taken slots now offer **Tell me if it frees**.
- Queue for one as **Prakriti** (`9802400002`). The button reads *On the list*.
- Try to queue for a free slot: refused, with "book it instead of queueing".
- Sign in to the venue panel and open **Waitlist**: Most wanted ranks the slots by how many
  people are on them.
- Cancel the booking on a queued slot from the venue panel. Everyone waiting gets a text
  (in the console log) and their entry flips to *told it is free*.
- Book that slot as one of the waiters: their entry becomes *booked*, the other stays open.
- Queue on **Half A** at Bhaktapur and cancel the **Full Pitch**. The half's waiter is told,
  because the tree says the half just came free too.
- In the platform panel, **Waitlist** shows every venue's queue and how many entries have
  converted into bookings. Removing one is audited.
