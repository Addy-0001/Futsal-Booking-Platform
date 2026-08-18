# F12 Seed Data — Venue Reviews and Ratings

Loaded by `python manage.py seed --only f12`. Depends on F01, F02 and F03.

## The one rule

**A review requires a booking that has been played.** Yours, finished, not cancelled, and
not already rated. That single rule is what separates this from an open comment box:
nobody can rate a venue they have never been to, and nobody can rate the same game twice.

The seed back-dates six of F02's bookings to create something to review.

## Seeded reviews

| Score | Comment | Note |
|---|---|---|
| 5 | Best surface in the valley | |
| 4 | Floodlights flicker on one side | **venue replied** |
| 2 | Half the lights out, changing room locked | the honest bad one |
| 5 | Turned up, played, went home | |
| 3 | Fine pitch, no water in the taps | |
| 1 | RUBBISH!!! worst place ever | **hidden by the platform** |

The spread is deliberate: an average of about 3.8 is more useful to look at than a wall of
fives, and the hidden one exercises moderation without pretending every low score is abuse.

## Three aspect scores

Court, lighting, facilities — the three things players in Kathmandu actually complain
about. Each is optional and averages separately, so a venue can see that its pitch is fine
and its changing rooms are not.

## Who can do what

| | Player | Venue | Platform |
|---|---|---|---|
| Write a review | ✅ own played games | — | — |
| Reply in public | — | ✅ once per review | — |
| Hide or publish | — | ❌ | ✅ audited |
| Delete | ✅ own | ❌ | ✅ audited |

**A venue cannot hide its own bad review.** That is the important line. A venue that could
bury criticism would make every good review on the platform worthless, so hiding is the
platform's power alone and every use of it is written to the activity log.

The venue gets a reply instead, shown under the review. One reply, not a thread — a public
argument between a venue and a player helps nobody.

## Ratings are computed, never stored

`venue_rating()` averages published reviews on read. Storing the number would mean a
reconciliation step every time one is hidden. Hiding a review immediately removes it from
the average, which is exactly what should happen.

The average rides along with the venue **list**, because it drives discovery — a player
choosing between three pitches wants to see it before clicking in.

## Only a first name is shown

`author_name` returns the first word of the full name, or "A player". A full name attached
to a complaint is more exposure than someone signed up for.

## What to try

- Open **/venues**. Cards now carry a star rating and a count.
- Open a venue with reviews: the average, the three aspect scores, and each review with the
  venue's reply underneath.
- Sign in as **Sabin** (`9802400001`) and open **/account/bookings**. Any played game not
  yet rated shows a *How was it?* prompt. Rate one with the star pickers.
- Try to review the same game twice: refused.
- Try to review an upcoming game: refused, it has not been played.
- In the venue panel, **Reviews** shows the averages and lets you reply. There is no hide
  button, and the screen says why.
- In the platform panel, **Reviews** filters to two stars or less. Hide one and watch the
  venue's average move on the public page. It is in the activity log.
