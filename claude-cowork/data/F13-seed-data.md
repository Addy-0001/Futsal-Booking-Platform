# F13 Seed Data — Venue Analytics Dashboard

**No seed of its own.** F13 has no models: every number is derived at read time from
bookings, payments, add-ons and reviews that F02, F03, F10 and F12 already seeded.

That is the design, not a shortcut. A stored report can drift from the ledger it claims to
describe; a computed one cannot. The cost is query time, which at one venue's volume is
nothing.

## What it reports

| Panel | Window | Answers |
|---|---|---|
| Headline | selectable, 7–365 days | games, booked value, collected, outstanding, cancellation rate, share booked through Booksal, rating |
| When people play | last 90 days | a weekday × hour heat grid, with the busiest slot named |
| Revenue by week | last 12 weeks | whether the trend is up or down |
| Who keeps coming back | last 180 days | the ten players with the most games, their spend and last visit |
| Court use | last 90 days | which courts earn their keep |

## Definitions worth knowing

**Games played** counts bookings in a blocking status. A cancelled booking is not a game,
so it never adds to value — but it does count toward the **cancellation rate**, which is
`cancelled / (played + cancelled)`. That is the number a venue actually feels.

**A no-show is not a cancellation.** The pitch was held and nobody turned up, so it still
counts as played and is reported separately.

**Booked value** is court time plus add-ons, matching what the counter collects. **Via
Booksal** is the share of games with `source=online` — the number that justifies the
commission, which is why it is on the platform view too.

**Walk-ins are left out of the loyal list.** A booking with no account has nobody to thank.

## The window is clamped

`days` is forced into 7–365 and a nonsense value falls back to 30. An unbounded window
would let anyone with the permission scan the whole table.

## Who can see it

Behind `analytics.view`, which is an owner-and-manager permission. Counter staff get a 403.
The seed gives **Nirajan** (`9841100003`, Dhanyentari staff) `analytics.view` as an extra
grant, so per-membership permission overrides are exercised by real data.

## What to try

- Sign in to the venue panel as **Deepak** (`9841100001`) and open **Analytics**.
- Change the window to 90 days and watch the headline move.
- The heat grid shades every cell against the busiest one; hover for the exact count.
- Sign in as **Nirajan** (`9841100003`): he is only staff, but his extra grant lets him in.
- Sign in as **Sanjay** (`9861300002`, Bhaktapur staff): 403, no Analytics tab.
- In the platform panel, **Analytics** puts every venue side by side. Cancellation rates
  over 20% are flagged red.
