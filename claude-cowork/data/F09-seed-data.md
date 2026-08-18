# F09 Seed Data — Player Board

Loaded by `python manage.py seed --only f09`. Depends on F01, F02 and F07.

## What a listing is, and is not

A listing is a **noticeboard post**. It reserves no court and holds no booking.
Someone can post "Friday 6pm at Bhaktapur" without ever having booked it, and nothing
in the system will catch that. That was a deliberate choice; the alternative was tying
every post to a real booking.

The venue is named for discovery and filtering only.

## Seeded games

| Post | Where | Join | Spots | Status |
|---|---|---|---|---|
| Need 2 for Friday evening | Bhaktapur Futsal | instant | 1 of 3 taken | open |
| Competitive 5-a-side, Sunday | Dhanyentari Futsal | **approval**, 1 waiting | 0 of 2 | open |
| Anyone free in Koteshwor tomorrow? | Koteshwor *(no venue)* | instant | 0 of 4 | open |
| Last night's game | Bhaktapur Futsal | instant | — | **expired** |

Four states on purpose:

- One **part-filled** game, so the spots counter is not sitting at zero.
- One **approval** game with somebody already waiting, so the host has a decision to make.
- One with **no Booksal venue**, only an area, proving the free-text path works.
- One that **already kicked off**, so the expired state is visible in moderation but
  hidden from the board.

## Free agents

| Player | Areas | Available | Level |
|---|---|---|---|
| Bibek Thapa | Bhaktapur, Thimi | Tue and Thu evenings | intermediate |
| Prakriti Karki | Kathmandu, Koteshwor | Weekends, any time | casual |

This is the half that makes it a board rather than a list of open games: a solo player
with nothing to join can still be found.

## Who sees a phone number

Numbers are the whole point here, so they are on the listing. But they are shown to
**signed-in users only**, so the board cannot be scraped or indexed.

| Viewer | Host's number | A joined player's number |
|---|---|---|
| Anonymous | hidden | hidden |
| Signed in | **visible** | hidden |
| The host | visible | **visible** |
| The player themselves | visible | visible |

Verified end to end: the host of the Friday game sees Prakriti's number, a signed-in
bystander sees her name but not her number, and anonymous sees neither.

## Join policies

Set per listing by the host:

- **instant** — first come, first served. The spot count is re-read at join time, so two
  people racing for the last spot cannot both get it.
- **approval** — the request sits pending and takes no spot until the host accepts.

A pending player holds nothing. Filling the last spot flips the listing to `full`;
someone pulling out flips it back to `open`.

## Notifications

Six new events, all with editable templates (F07):

`game.joined` · `game.join_request` · `game.join_approved` · `game.join_declined` ·
`game.left` · `game.removed`

The host is told when someone joins or pulls out; the player is told when accepted,
declined, or removed.

## Expiry

Celery beat sweeps every five minutes and marks any listing whose kick-off has passed
as `expired`. Swept rather than computed on read, so a request arriving a second after
kick-off cannot join a stale row.

## What to try

- Open **Find a game** signed out. The numbers are missing, with a prompt to sign in.
- Sign in as **Bibek** (`9741500001`) and the host numbers appear.
- Join the Friday game: instant, you are straight in, and Sabin gets a text (in the
  console log).
- Ask to join the **Competitive** game: it sits pending and takes no spot.
- Sign in as **Bibek** as its host and accept or decline from the same board.
- Check **Player board** in the platform panel: the expired game is there, and taking
  a post down is recorded in the activity log.
- Fill out **List yourself** under your account to appear on the free agent tab.
