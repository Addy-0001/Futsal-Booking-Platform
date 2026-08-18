# F07 Seed Data — Notifications and Phone Verification

Loaded by `python manage.py seed --only f07`. Templates are created **before** any
feature runs, because a booking created without a template would silently send nothing.

## Nothing is actually texted in development

`SMS_BACKEND` defaults to the console backend, which logs the message instead of sending
it. No credentials, no cost, no texting a real person by running the seed.

| Backend | Setting | Use |
|---|---|---|
| Console | `apps.notifications.backends.console.ConsoleBackend` | development, the default |
| In memory | `apps.notifications.backends.locmem.LocMemBackend` | tests, collects an outbox |
| Sparrow SMS | `apps.notifications.backends.sparrow.SparrowBackend` | Nepal, needs `SPARROW_TOKEN` |

Swap with one env var. Nothing else in the codebase knows how sending works.

## Templates

Nine, one per event, all editable from the platform panel without a deploy.

| Event | When it fires |
|---|---|
| `booking.confirmed` | A booking is made |
| `booking.reminder` | Scheduled, N hours before kickoff |
| `booking.cancelled` | A booking is cancelled |
| `booking.new_for_venue` | To staff, if the venue opted in |
| `payment.received` | Staff record a payment |
| `otp.verify` | Someone asks to verify their number |
| `regular.requested` / `.approved` / `.rejected` | **F06.** Templates exist; nothing emits them yet |

Placeholders are `{braces}`. An unknown one is left visible rather than raising, so a bad
edit produces an odd message instead of no message at all.

## Per-venue settings

Deliberately different, so every path is visible in one seed:

| Venue | Notifications | Reminder | Tell staff |
|---|---|---|---|
| Bhaktapur Futsal | on | 4h before | **yes** |
| Prime Futsal | on | 2h before | no |
| Dhanyentari Futsal | **off** | — | no |

Dhanyentari being off is the point: its players get nothing at all, which is a state a
venue might genuinely want while still setting up.

## What the seed produces

16 notifications: 8 confirmations already sent, 8 reminders sitting **pending** with a
`scheduled_for` in the future. That mix is what makes the delivery log worth looking at.

Reminders are stored with a scheduled time and swept by Celery every two minutes, rather
than handed to the broker with a long countdown. A booking two weeks out would otherwise
sit inside a queue where it cannot be inspected, edited or cancelled.

## Running the worker

Nothing extra is needed in development: `CELERY_EAGER` defaults to `True`, so sends run
inline. For the real thing:

```bash
redis-server
celery -A config worker -l info
celery -A config beat -l info     # sweeps due reminders
```

Set `CELERY_EAGER=False` once a broker is running.

## What to try

- Open **Messaging** in the platform panel (`9801000001`). The log shows sent
  confirmations and pending reminders side by side.
- Edit the `booking.confirmed` template, then make a booking on the public site. The new
  wording is used immediately.
- Turn a template off and book again: nothing is sent, and nothing breaks.
- Register a new account on the public site. It asks for the six digit code, and the code
  is in the server log because the console backend printed it.
- Cancel a booking and watch its pending reminder flip to `cancelled` in the log. A
  reminder for a game that is not happening is worse than no reminder.
- Open Dhanyentari's venue page in the platform panel, Settings tab: notifications are
  off, so its bookings generate nothing.
