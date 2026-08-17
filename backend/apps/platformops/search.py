"""One search box that reaches everything.

An operator on the phone has a name or a number, not a venue id. This answers
"who or what is this?" across the whole estate in a single request.
"""

from django.db.models import Q
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import IsPlatformAdmin
from apps.bookings.models import Booking
from apps.venues.models import Court, Venue

from .models import Ticket

LIMIT = 6


class SearchView(APIView):
    permission_classes = [IsPlatformAdmin]

    def get(self, request):
        q = (request.query_params.get("q") or "").strip()
        if len(q) < 2:
            return Response({"query": q, "groups": []})

        groups = []

        venues = Venue.objects.filter(
            Q(name__icontains=q) | Q(city__icontains=q) | Q(slug__icontains=q)
        )[:LIMIT]
        if venues:
            groups.append(
                {
                    "label": "Venues",
                    "results": [
                        {
                            "id": v.pk,
                            "title": v.name,
                            "detail": v.city or v.address,
                            "route": f"/venues?venue={v.pk}",
                            "muted": not v.is_active,
                        }
                        for v in venues
                    ],
                }
            )

        people = User.objects.filter(
            Q(full_name__icontains=q) | Q(phone__icontains=q) | Q(email__icontains=q)
        )[:LIMIT]
        if people:
            groups.append(
                {
                    "label": "People",
                    "results": [
                        {
                            "id": u.pk,
                            "title": u.full_name or u.phone,
                            "detail": f"{u.phone} · {u.platform_role}",
                            "route": f"/people?q={u.phone}",
                            "muted": not u.is_active,
                        }
                        for u in people
                    ],
                }
            )

        courts = Court.objects.select_related("venue").filter(name__icontains=q)[:LIMIT]
        if courts:
            groups.append(
                {
                    "label": "Courts",
                    "results": [
                        {
                            "id": c.pk,
                            "title": c.name,
                            "detail": c.venue.name,
                            "route": f"/venues?venue={c.venue_id}&tab=courts",
                            "muted": not c.is_active,
                        }
                        for c in courts
                    ],
                }
            )

        # Bookings are searched by the person on them, which is what an operator
        # actually has when someone calls about "my booking".
        bookings = (
            Booking.objects.select_related("court__venue", "user")
            .filter(
                Q(guest_name__icontains=q)
                | Q(guest_phone__icontains=q)
                | Q(user__full_name__icontains=q)
                | Q(user__phone__icontains=q)
            )
            .order_by("-start_at")[:LIMIT]
        )
        if bookings:
            groups.append(
                {
                    "label": "Bookings",
                    "results": [
                        {
                            "id": b.pk,
                            "title": f"{b.who} · {b.court.venue.name}",
                            "detail": f"{b.start_at:%d %b %H:%M} · {b.court.name}",
                            "route": f"/bookings?q={b.who}",
                            "muted": b.status == "cancelled",
                        }
                        for b in bookings
                    ],
                }
            )

        tickets = Ticket.objects.filter(subject__icontains=q)[:LIMIT]
        if tickets:
            groups.append(
                {
                    "label": "Tickets",
                    "results": [
                        {
                            "id": t.pk,
                            "title": t.subject,
                            "detail": f"{t.status} · {t.category}",
                            "route": f"/support?ticket={t.pk}",
                            "muted": not t.is_open,
                        }
                        for t in tickets
                    ],
                }
            )

        return Response({"query": q, "groups": groups})


class BulkUserActionView(APIView):
    """Deactivate or restore several accounts at once."""

    permission_classes = [IsPlatformAdmin]

    def post(self, request):
        from .services import record

        ids = request.data.get("ids") or []
        activate = bool(request.data.get("activate"))
        if not ids:
            return Response({"ids": ["Pick at least one person."]}, status=400)

        # Never let a bulk action lock out the operator running it.
        users = User.objects.filter(pk__in=ids).exclude(pk=request.user.pk)
        if not activate:
            users = users.exclude(platform_role="admin")

        count = users.update(is_active=activate)
        record(
            request,
            "user.bulk_activate" if activate else "user.bulk_deactivate",
            None,
            summary=f"{'Restored' if activate else 'Deactivated'} {count} accounts",
        )
        return Response({"updated": count})
