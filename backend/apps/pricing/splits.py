"""Splitting a bill across the players who turned up.

No new model. A split is several `Payment` rows against the same booking, each
noting who paid, so the existing ledger, cash-up and balance all keep working
with no reconciliation step. The only thing that needed writing is the
arithmetic, because getting rounding wrong at a counter is how tills go short.
"""

from decimal import ROUND_DOWN, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

# Nepali futsal is a cash trade and nobody carries paisa, so splits land on
# whole rupees. The remainder goes to one payer rather than vanishing.
RUPEE = Decimal("1")
MAX_WAYS = 30


def even_split(total, ways):
    """Split `total` into `ways` whole-rupee parts that add back up exactly.

    The remainder is loaded onto the first part: somebody has to carry the odd
    rupees, and one person paying two more is easier to say out loud than
    everyone paying a different amount.
    """
    total = Decimal(total)
    if total <= 0:
        raise ValidationError({"detail": "There is nothing left to split."})
    if ways < 2:
        raise ValidationError({"ways": "Split between at least two people."})
    if ways > MAX_WAYS:
        raise ValidationError({"ways": f"At most {MAX_WAYS} ways."})

    base = (total / ways).quantize(RUPEE, rounding=ROUND_DOWN)
    parts = [base] * ways
    remainder = total - base * ways
    if remainder:
        parts[0] = base + remainder
    return parts


def preview(booking, ways):
    """What each person would pay, without recording anything."""
    parts = even_split(booking.balance, ways)
    return {
        "total_due": booking.total_due,
        "already_paid": booking.amount_paid,
        "outstanding": booking.balance,
        "ways": ways,
        "parts": parts,
        # True when it does not divide evenly, so the counter can say so out loud.
        "uneven": len(set(parts)) > 1,
    }


@transaction.atomic
def record_split(booking, parts, *, by=None):
    """Record each part as its own payment against the booking.

    `parts` is a list of `{"amount", "method", "name"}`. Written in one
    transaction: half a split recorded is worse than none, because the counter
    would then have to work out which people had already paid.

    Deliberately sends no SMS. Everyone is standing at the counter, and one text
    per payer would be several messages about one game.
    """
    if not parts:
        raise ValidationError({"parts": "Nothing to record."})

    from .payments import Method, Payment

    total = Decimal("0")
    rows = []
    for index, part in enumerate(parts, start=1):
        try:
            amount = Decimal(str(part["amount"])).quantize(Decimal("0.01"))
        except (KeyError, TypeError, ValueError, ArithmeticError):
            raise ValidationError({"parts": "Every part needs an amount."})
        if amount <= 0:
            raise ValidationError({"parts": "Every part must be more than zero."})

        method = part.get("method") or Method.CASH
        if method not in Method.values:
            raise ValidationError({"parts": f"{method} is not a payment method."})

        name = (part.get("name") or "").strip()[:120]
        label = f"Split {index}/{len(parts)}"
        rows.append(
            Payment(
                booking=booking,
                amount=amount,
                method=method,
                # The name is half the point: cash-up has to show who is short.
                note=f"{label} · {name}" if name else label,
                recorded_by=by,
            )
        )
        total += amount

    Payment.objects.bulk_create(rows)
    booking.refresh_from_db()
    return {
        "payments": len(rows),
        "collected": total,
        "balance": booking.balance,
        "payment_status": booking.payment_status,
    }
