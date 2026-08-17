"""Audit recording and impersonation.

Both exist because platform operators act on data that is not theirs. That is a
capability worth having and a capability worth logging.
"""

from datetime import timedelta

from django.forms.models import model_to_dict
from rest_framework_simplejwt.tokens import AccessToken

from .models import AuditEvent

# Fields never worth diffing or storing in an audit row.
SKIP_FIELDS = {"password", "last_login", "created_at", "updated_at"}


def snapshot(instance):
    """A plain dict of an instance, safe to store as JSON."""
    if instance is None:
        return {}
    data = model_to_dict(instance)
    return {
        k: (str(v) if not isinstance(v, (str, int, float, bool, type(None), list)) else v)
        for k, v in data.items()
        if k not in SKIP_FIELDS
    }


def diff(before, after):
    """Only what actually changed, so a reviewer is not reading noise."""
    changed = {}
    for key in set(before) | set(after):
        was, now = before.get(key), after.get(key)
        if was != now:
            changed[key] = {"from": was, "to": now}
    return changed


def client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def record(request, action, target=None, *, venue=None, before=None, after=None, summary=""):
    """Write one audit row.

    `before` and `after` are snapshots; only the difference is stored.
    """
    user = getattr(request, "user", None)
    changed = diff(before or {}, after or {}) if (before or after) else {}

    return AuditEvent.objects.create(
        actor=user if getattr(user, "is_authenticated", False) else None,
        on_behalf_of=getattr(request, "impersonated_by", None),
        action=action,
        target_type=target.__class__.__name__ if target is not None else "",
        target_id=str(getattr(target, "pk", "") or ""),
        target_label=str(target)[:200] if target is not None else "",
        venue=venue,
        summary=summary[:300],
        before={k: v["from"] for k, v in changed.items()},
        after={k: v["to"] for k, v in changed.items()},
        ip=client_ip(request),
    )


# Long enough to fix a venue's problem while on the phone, short enough that a
# leaked token is not a standing key to someone else's account.
IMPERSONATION_MINUTES = 30


def impersonation_token(admin, target_user):
    """A short-lived access token that acts as `target_user`.

    Deliberately no refresh token: an impersonation session expires and cannot be
    silently extended.
    """
    token = AccessToken.for_user(target_user)
    token.set_exp(lifetime=timedelta(minutes=IMPERSONATION_MINUTES))
    token["imp_by"] = admin.pk
    token["imp_by_name"] = admin.full_name or admin.phone
    return {
        "access": str(token),
        "expires_in": IMPERSONATION_MINUTES * 60,
        "acting_as": {
            "id": target_user.pk,
            "name": target_user.full_name or target_user.phone,
            "phone": target_user.phone,
        },
    }
