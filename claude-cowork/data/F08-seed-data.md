# F08 Seed Data — Tournaments and Leagues

Loaded by `python manage.py seed --only f08`. Depends on F01 and F02.

Two tournaments in deliberately different states, because a finished bracket and a
league still taking entries exercise completely different screens.

## Bhaktapur Dashain Cup — a finished knockout

| | |
|---|---|
| Venue | Bhaktapur Futsal |
| Format | Knockout, 6 teams in an 8-slot bracket |
| Entry fee | Rs. 2,500 |
| Status | **finished**, won by Sallaghari FC |
| Fixtures | 7 matches across 3 rounds, all played |

Six teams in an eight-slot bracket means **two byes**, and they go to the top two seeds
(Sallaghari FC and Thimi Warriors), which is the convention every player expects. A bye
is recorded as a walkover rather than a fixture waiting to be played, so it never blocks
the tournament from finishing.

## Kathmandu Evening League — mid-registration

| | |
|---|---|
| Venue | Dhanyentari Futsal |
| Format | League, everyone plays everyone once |
| Entry fee | Rs. 5,000 |
| Status | **open**, 4 accepted of 8 |
| Pending | Basundhara Rovers and Chabahil XI, waiting on the venue |

Room is left on purpose so the public entry path is reachable. Two entries sit in the
approval queue, so the venue panel does not open onto an empty screen.

Fixtures are **not** generated yet, which is the honest state for a league still taking
entries: generating early would produce a table missing half its teams.

## How court time works

A fixture holds its court by creating a **real Booking**. The F02 conflict engine is the
only authority on whether a pitch is free, so:

- A tournament cannot double-book a court, and neither can a player book over a fixture.
- The **court tree applies**: holding Bhaktapur's full pitch blocks both 5-a-side halves.
- Rescheduling or regenerating **releases** the old slot first, so a reshuffle never leaves
  orphaned bookings blocking the pitch.
- Deleting a tournament releases every court it held.

Those bookings are recorded as `counter` source, so **no platform commission** is charged.
The venue organised the tournament; the platform did not send it.

## Auto-scheduling

Fixtures are laid onto the first free slots from the tournament's start date, at the
match length, across whichever courts the organiser picks. Existing bookings are worked
around rather than overwritten.

Matches that will not fit are left **unscheduled and counted**, not crammed in. A
tournament that does not fit in its own dates is something the organiser has to see.

Matches with both teams still TBC are scheduled too: a knockout reserves the final's
court before anyone knows who is in it.

## What to try

- Open **Tournaments** on the public site. The Dashain Cup shows a completed bracket with
  a champion; the league shows as taking entries.
- Enter a team in the league as a player. It lands as *pending*, and appears under
  "your entries".
- Sign in to the venue panel as **Deepak** (`9841100001`, Dhanyentari owner) and approve
  it. Then take the Rs. 5,000 entry fee.
- Hit **Generate fixtures** on the league: with 5 accepted teams you get 10 matches.
- Hit **Auto-schedule**: watch them land on free evening slots, working around the
  bookings F02 already made.
- Open the venue's **Schedule** screen for those days. The tournament matches are there
  as bookings, blocking the pitch.
- Try to book one of those slots on the public site. It is gone, exactly as if another
  player had taken it.
- Record a drawn knockout result: refused, because a knockout has to separate the teams.
