# F06 Seed Data — Regular Bookings

Loaded by `python manage.py seed --only f06`. Depends on F01, F02, F03 and F07.

## What a regular is

An **arrangement**, not a booking: "Wednesdays, 7 to 8, until further notice". The court
time is held by ordinary `Booking` rows, created eight weeks ahead and topped back up
nightly, so the F02 conflict engine stays the only authority on whether a pitch is free.

A regular gets **no privilege** over a player who booked first.

## Seeded regulars

| Who | Slot | Venue | Rate | Status |
|---|---|---|---|---|
| Sabin Gurung | Wednesdays 19:00–20:00 | Bhaktapur Futsal | **Rs. 1,200** negotiated | running |
| Bibek Thapa | Fridays 07:00–08:00 | Dhanyentari Futsal | normal rates | running |
| Prakriti Karki | Sundays 17:00–18:00 | Bhaktapur Futsal | — | **waiting** |
| Prakriti Karki | Saturdays 18:00–19:00 | Bhaktapur Futsal | — | **declined** |

All four states, on purpose: one running at a discount, one running at list price, one in
the approval queue, one declined with a reason on it.

## The two kinds of gap

Both live regulars have a **missed week**, which is the interesting part of this feature.

**Sabin's first Wednesday is already taken.** Not staged — F02 seeded a real booking into
that slot, and the regular respected it. The player who booked first keeps the pitch, and
the week is recorded as `That slot is already booked.`

**Bibek's third Friday is blocked.** The seed takes that morning off the market for
maintenance before approving, so a venue-side closure is visible too.

A skipped week is **recorded, not retried**. Once a player has been told there is no pitch
on the 4th, quietly giving it back later is worse than leaving the venue to arrange it.

## Prices vary week to week

Bibek is on normal rates, and his weeks are not all the same number: the first falls on a
holiday and prices at Rs. 2,400 where the rest are Rs. 1,200. Sabin's are all Rs. 1,200
flat, because a negotiated rate short-circuits the pricing engine entirely.

Both are worth seeing side by side — it is the whole reason the rate field exists.

## What gets sent

Approving a regular books eight weeks but sends **one** text, not eight. Each of those
games still gets its own reminder before kick-off, because a regular still wants to know
their game is today.

| Event | When |
|---|---|
| `regular.requested` | The player asks |
| `regular.approved` | The venue accepts |
| `regular.rejected` | The venue declines, with the reason |
| `regular.week_skipped` | One week could not be held |
| `regular.ended` | The arrangement stops |

Ending a regular is the same trade in reverse: every future week is cancelled quietly and
the player gets one message about the regular, not one per freed slot.

## Commission

Every week is a `source=online` booking, so the platform earns commission on all of them.
Ending a regular credits back the commission on the weeks that never happened.

## What to try

- Sign in to the venue panel as **Pratik** (`9861300001`, Bhaktapur owner) and open
  **Regulars**. Prakriti's Sunday request is waiting.
- Approve it with a weekly rate of 1000. Eight weeks are booked at that price.
- Approve it with the rate blank instead, and each week prices itself.
- Click Sabin's name: the week list shows the clash on the first Wednesday, and every
  other week held at Rs. 1,200.
- Open the venue's **Schedule** for a Wednesday eight weeks out. The regular is there as a
  normal booking, holding the pitch.
- Try to book that slot on the public site. It is gone, like any other taken slot.
- Press **End**, and those weeks go straight back on sale.
- On the public site as **Sabin** (`9802400001`), pick any free slot on a venue page and
  choose **Every week?** — it lands in the venue's queue.
- Check **/account/regulars**: status, the agreed rate, and the upcoming weeks including
  the gap.
- In the platform panel, **Regulars** lists every venue's, and an operator can approve or
  end one directly. Both actions are written to the activity log.
- Staff (`9861300002`) get a 403: a standing rate is a commercial decision, so it sits
  with owners and managers next to pricing.
