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

## Bhaktapur Champions Trophy — groups then knockout

Eight teams at Bhaktapur, two groups of four, top two from each into the semi-finals.
Seeded mid-competition on purpose: **the group stage is decided, the semis are played,
and the final is still to come**, so both halves of the format are visible at once.

The draw is random, so which teams are in which group changes every time you reseed.
What does not change is the shape:

| | |
|---|---|
| Matchdays 1-3 | Group A and Group B play in parallel, six matches each |
| Matchday 4 | Semi-finals: A1 v B2 and B1 v A2 |
| Matchday 5 | Final, still `scheduled` |

Scores are varied deliberately so the tables separate on goal difference rather than
finishing level on points.

**The bracket keeps group rivals apart.** Group A's winner meets Group B's runner-up,
never its own group. With byes in the bracket a repair pass swaps the away sides to keep
that true.

**A group match may be drawn. A semi-final may not.** That is decided per match by whether
it belongs to a group, not by the tournament's format.

**The group stage finishing does not finish the tournament** — the bracket has not been
drawn yet, so the status stays `running`.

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
- Open the **Champions Trophy** on the public site: two group tables with the qualifying
  places marked, the group matches by matchday, then the bracket.
- In the venue panel, record the final. The champion appears and the tournament finishes.
- Create a new tournament with format **Groups, then knockout**. Set four groups with room
  for only six teams and it refuses: four groups need eight.
- Draw the groups with fewer than two teams a group and it refuses, naming the shortfall.
- Press **Draw the knockout** before the groups are done: refused, with the number of
  matches still to play.
