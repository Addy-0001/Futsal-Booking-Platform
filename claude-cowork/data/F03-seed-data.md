# F03 Seed Data — Pricing and Payments

Loaded by `python manage.py seed --only f03`. Depends on F01 and F02.
Bookings created by F02 are re-priced when this runs, so the whole seed stays coherent.

## Price rules

Two kinds, resolved in two stages. A **base** rule sets the hourly rate for a time
window; a **surcharge** multiplies whatever the base resolved to. That split is why
"1500 in the evening, doubled on a holiday" is two rules and not one row per combination.

### Dhanyentari Futsal — the full bracket set

| Rule | Kind | When | Rate |
|---|---|---|---|
| Morning | base | 06:00–11:00 | Rs. 1,200/hr |
| Daytime | base | 11:00–17:00 | Rs. 1,000/hr |
| Evening | base | 17:00–21:00 | Rs. 1,500/hr |
| Badminton | base | all day, Badminton Court only | Rs. 600/hr |
| Weekend evenings | surcharge | Sat & Sun 17:00–21:00 | 1.25x |
| Public holiday | surcharge | holidays | 2x |

Advance policy: **none**. Players pay after the game.

### Prime Futsal — deliberately simple

One rule: Rs. 1,100/hr, all day, every day. Advance policy: **flat Rs. 500**.

### Bhaktapur Futsal — prices follow the court tree

| Rule | Kind | When | Rate |
|---|---|---|---|
| Half court | base | 06:00–17:00 | Rs. 900/hr |
| Half court evening | base | 17:00–20:00 | Rs. 1,300/hr |
| Full pitch | base | 06:00–17:00, Full Pitch only | Rs. 1,600/hr |
| Full pitch evening | base | 17:00–20:00, Full Pitch only | Rs. 2,200/hr |
| Holiday flat rate | **fixed price** | holidays | Rs. 2,500/hr flat |

Advance policy: **30% of the total**. The full pitch costs more than a half but less
than two halves, which is what makes the tree interesting to price against.

## Holidays

Per venue, not a shared national calendar. Nepali public holidays move each year and
venues disagree about which ones they surcharge.

**Today + 3 days** is seeded as *Constitution Day* at Dhanyentari and Bhaktapur.
Prime has no holidays, so it is unaffected.

The two venues price that day differently on purpose, because both styles exist:

| | Normal day 13:00 / 18:00 | Holiday 13:00 / 18:00 |
|---|---|---|
| Dhanyentari (**2x surcharge**) | 1,000 / 1,500 | 2,000 / 3,000 |
| Bhaktapur Full Pitch (**fixed price**) | 1,600 / 2,200 | 2,500 / 2,500 |

The surcharge scales each bracket. The fixed price flattens them, ignoring both the
bracket and any surcharge.

## Resolution rules worth knowing

A **fixed price** short-circuits everything. If one matches, it sets the rate and no
surcharge is applied, even a more specific base rule loses to it.

Otherwise, when two base rules both match, the **more specific** one wins:

1. A rule for one court beats a venue-wide rule
2. A holiday rule beats a chosen-days rule, which beats an everyday rule
3. A timed window beats all-day
4. On a genuine tie, the **higher** rate wins, so a venue that writes two overlapping
   rules never undercharges by accident

The seeded badminton booking shows this stacking. On the holiday it costs **Rs. 1,200**:
the court-specific Rs. 600 rate beat the venue's Rs. 1,000 daytime rate, then the
holiday surcharge doubled it.

## Seeded bookings, priced

| When | Venue | Court | Price | Advance | Paid | Status |
|---|---|---|---|---|---|---|
| +1d 07:00 | Prime | Main Pitch | 1,100 | 500 | 1,100 | paid |
| +1d 18:00 | Dhanyentari | Futsal A | 1,500 | — | 1,500 | paid |
| +1d 18:00 | Dhanyentari | Futsal B | 1,500 | — | 0 | unpaid |
| +1d 18:00 | Bhaktapur | Half A | 1,300 | 390 | 390 | partial |
| +1d 18:00 | Bhaktapur | Half B | 1,300 | 390 | 0 | unpaid |
| +1d 19:00 | Bhaktapur | Full Pitch | 2,200 | 660 | 0 | unpaid |
| +2d 17:00 | Bhaktapur | Full Pitch | 2,200 | 660 | 2,200 | paid |
| +2d 19:00 | Bhaktapur | Half A | 1,300 | 390 | 390 | partial |
| +2d 20:00 | Prime | Main Pitch | 1,100 | 500 | 0 | unpaid |
| +3d 16:00 | Dhanyentari | Badminton | 1,200 | — | 1,200 | paid **(holiday, 2x)** |

Four paid, two part-paid on an advance, four unpaid. Payment methods are split between
cash and eSewa so the cash-up screen has something to reconcile.

## Totals

12 price rules, 2 holidays, 10 bookings priced, 6 payments.

## What to try

- Open Bhaktapur's **Full Pitch** on the public site. Evening slots read Rs. 2,200,
  daytime Rs. 1,600, while the halves read 1,300 and 900.
- Move to **+3 days** at Dhanyentari. Every price doubles, and the day is flagged
  as a holiday.
- Sign in as **Sanjay** (`9861300002`, Bhaktapur staff) and open the takings screen.
  He can record payments but not change prices.
- Sign in as **Pratik** (`9861300001`, Bhaktapur owner) to edit price rules.
  Staff get a 403 on the same screen.
- Compare the two holiday styles: Bhaktapur reads Rs. 2,500 at every hour on the
  holiday, while Dhanyentari's brackets each double.
- Note that no booking is ever re-priced. Edit the evening rate and the existing
  bookings keep the amount they were quoted.
