# F10 Seed Data — Equipment Rental and Add-ons

Loaded by `python manage.py seed --only f10`. Depends on F01, F02 and F03.

## What an add-on is

A **catalogue item with a price**, not stock. Each venue lists what it sells, players order
it with the booking, and the counter collects it alongside the court fee.

Charged **once per booking**, however long the game runs. A set of bibs costs what it costs
whether it is used for one hour or two.

## The catalogue

**Dhanyentari Futsal** — multi-sport, so it has both shared and sport-only kit:

| Item | Price | Applies to |
|---|---|---|
| Water | Rs. 60 per 1L bottle | every sport |
| Cola | Rs. 80 per can | every sport |
| Bibs | Rs. 200 per set of 6 | futsal |
| Futsal boots | Rs. 300 per pair | futsal |
| Racket hire | Rs. 150 per racket | badminton |
| Shuttles | Rs. 450 per tube | badminton |

**Bhaktapur Futsal** — keeps it simple: Water (Rs. 50), Bibs (Rs. 150), Match ball (Rs. 100).

**Prime Futsal** — charges more and lends goalkeeper gloves nobody else does: Water
(Rs. 70), Bibs (Rs. 250), Goalkeeper gloves (Rs. 200).

Three venues at three price points for the same bibs, on purpose: it proves the catalogue
is per-venue and that nothing is shared or hard-coded.

## Sport filtering is the thing to check

Dhanyentari has futsal pitches, a badminton hall, and a pool. Book the **badminton hall**
and you are offered water, cola, rackets and shuttles — **not** bibs or futsal boots. Book
a **futsal pitch** and it is the other way round.

An item with no sport shows everywhere. That is what stops a badminton booking being
offered a match ball.

## Bookings with extras

Four of F02's upcoming bookings carry an order, so totals and cash-up have something real
in them:

| Venue | Court | Extras | Total |
|---|---|---|---|
| Prime Futsal | Main Pitch | 1 × Bibs | Rs. 1,100 + 250 = **1,350** |
| Bhaktapur Futsal | Half A | 2 × Water, 1 × Match ball | Rs. 1,300 + 200 = **1,500** |
| Dhanyentari Futsal | Futsal A | 4 × Water | Rs. 1,500 + 240 = **1,740** |
| Dhanyentari Futsal | Futsal B | 6 × Water, 2 × Bibs | Rs. 1,500 + 760 = **2,260** |

The other six bookings have nothing on them. A venue where every booking has an order
would not look like a real day.

## Money

`booking.price` stays court time only. `addons_total` and `total_due` sit beside it.

- **The counter collects `total_due`.** `balance` and `payment_status` follow it, so a
  player who pays only the court fee reads as *part paid*.
- **Commission is charged on `price` alone.** Booksal sent the booking; the bibs and water
  are the venue's own trade. Nothing in the billing app changed to make this true — it
  reads `price`, and add-ons were deliberately kept out of it.
- **Cash-up splits the two**: `court_value`, `addons_value`, and `expected` as the sum.

## Prices are frozen on the line

A line copies the item's name and price when it is ordered, exactly like the booking's own
price. Reprice bibs from Rs. 200 to Rs. 500 and yesterday's bill still reads Rs. 200.

That is also why a sold item cannot be deleted: retiring it hides it from the catalogue and
leaves past bills intact.

## No stock tracking

Ordering checks **nothing** about how many the venue owns. Twelve bibs can be promised to
two games at seven o'clock and nobody finds out until the counter.

That was a deliberate call. `max_per_booking` catches a typo ordering two hundred bibs, but
it is a per-order cap, not inventory. The upgrade path is marked with a `ponytail:` comment
on the model: a `quantity` field plus a check against lines on overlapping bookings, which
is the same shape as the court conflict query.

## What to try

- Book a **Dhanyentari futsal** slot on the public site. Open **Add bibs, water or kit**:
  bibs, boots, water, cola. The total updates as you step quantities up.
- Book the **badminton hall** instead. Rackets and shuttles, no bibs.
- Confirm the booking, then check **/account/bookings**: the order is listed and the price
  shown is the whole bill.
- Change your mind: post a new basket to the same booking and it replaces the old one
  rather than adding to it.
- Sign in to the venue panel as **Deepak** (`9841100001`) and open **Extras**. Reprice bibs
  and confirm the existing bookings do not move.
- Try to remove an item that has been sold: it is retired instead, and reappears under
  *Retired* with an **Offer again** button.
- On **Bookings**, press **Extras** on any booking to add water at the counter. Works even
  on a game that has already finished.
- Check **Takings**: Booked now reads "Rs. X court, Rs. Y extras".
- Sign in as **Nirajan** (`9841100003`, staff) — no Extras tab. An add-on price is a price,
  so the catalogue sits behind `pricing.manage`. He can still add extras to a booking.
- In the platform panel, **Extras** lists every venue's catalogue and a Sales tab per
  venue. Edits there are written to the activity log.
