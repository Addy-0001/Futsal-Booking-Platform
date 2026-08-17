from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Membership, PlatformRole, User, VenueRole
from apps.accounts.permissions import IsPlatformAdmin
from apps.venues.models import Venue

from .models import AuditEvent, Ticket, TicketMessage, TicketStatus
from .serializers import (
    AuditEventSerializer,
    ImpersonateSerializer,
    MembershipWriteSerializer,
    PlatformUserCreateSerializer,
    PlatformUserSerializer,
    PlatformVenueWriteSerializer,
    TicketDetailSerializer,
    TicketMessageSerializer,
    TicketSerializer,
)
from .services import impersonation_token, record, snapshot


class AuditedModelViewSet(viewsets.ModelViewSet):
    """A viewset that writes an audit row for every write.

    Platform operators edit data belonging to other people. Every create, update
    and delete leaves a trail naming who did it and exactly what changed.
    """

    permission_classes = [IsPlatformAdmin]
    audit_name = "record"

    def audit_venue(self, instance):
        """Which venue this row belongs to, for filtering the log by venue."""
        return getattr(instance, "venue", None)

    def perform_create(self, serializer):
        instance = serializer.save()
        record(
            self.request,
            f"{self.audit_name}.create",
            instance,
            venue=self.audit_venue(instance),
            after=snapshot(instance),
            summary=f"Created {instance}",
        )

    def perform_update(self, serializer):
        before = snapshot(self.get_object())
        instance = serializer.save()
        record(
            self.request,
            f"{self.audit_name}.update",
            instance,
            venue=self.audit_venue(instance),
            before=before,
            after=snapshot(instance),
            summary=f"Updated {instance}",
        )

    def perform_destroy(self, instance):
        record(
            self.request,
            f"{self.audit_name}.delete",
            instance,
            venue=self.audit_venue(instance),
            before=snapshot(instance),
            summary=f"Deleted {instance}",
        )
        instance.delete()


class PlatformUserViewSet(AuditedModelViewSet):
    audit_name = "user"

    def get_queryset(self):
        qs = User.objects.annotate(booking_count=Count("bookings")).prefetch_related(
            "memberships__venue"
        )
        params = self.request.query_params
        if q := params.get("q"):
            qs = qs.filter(
                Q(full_name__icontains=q) | Q(phone__icontains=q) | Q(email__icontains=q)
            )
        if role := params.get("role"):
            qs = qs.filter(platform_role=role)
        if params.get("venue"):
            qs = qs.filter(memberships__venue_id=params["venue"])
        if params.get("active") == "false":
            qs = qs.filter(is_active=False)
        return qs.order_by("-date_joined")

    def get_serializer_class(self):
        return (
            PlatformUserCreateSerializer
            if self.action == "create"
            else PlatformUserSerializer
        )

    def audit_venue(self, instance):
        return None

    def perform_destroy(self, instance):
        # Users own bookings and payments. Deactivate rather than delete, so
        # history stays intact and the phone number stays claimed.
        before = snapshot(instance)
        instance.is_active = False
        instance.save(update_fields=["is_active"])
        record(
            self.request,
            "user.deactivate",
            instance,
            before=before,
            after=snapshot(instance),
            summary=f"Deactivated {instance}",
        )

    @action(detail=True, methods=["post"], url_path="set-password")
    def set_password(self, request, pk=None):
        user = self.get_object()
        password = request.data.get("password") or ""
        if len(password) < 8:
            return Response(
                {"password": ["Use at least 8 characters."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.set_password(password)
        user.save(update_fields=["password"])
        # Never log the password itself, only that it was reset.
        record(request, "user.set_password", user, summary=f"Reset password for {user}")
        return Response({"detail": "Password updated."})


class PlatformMembershipViewSet(AuditedModelViewSet):
    """Venue staff and their roles, managed from the platform panel."""

    audit_name = "membership"
    serializer_class = MembershipWriteSerializer

    def get_queryset(self):
        qs = Membership.objects.select_related("user", "venue")
        if venue := self.request.query_params.get("venue"):
            qs = qs.filter(venue_id=venue)
        if user := self.request.query_params.get("user"):
            qs = qs.filter(user_id=user)
        return qs


class PlatformVenueViewSet(AuditedModelViewSet):
    """Full venue CRUD, including lifecycle."""

    audit_name = "venue"
    serializer_class = PlatformVenueWriteSerializer
    lookup_field = "pk"

    def get_queryset(self):
        qs = Venue.objects.all()
        if q := self.request.query_params.get("q"):
            qs = qs.filter(Q(name__icontains=q) | Q(city__icontains=q))
        return qs.order_by("name")

    def audit_venue(self, instance):
        return instance

    def perform_destroy(self, instance):
        # Venues own courts, bookings and money. Suspend rather than delete.
        before = snapshot(instance)
        instance.is_active = False
        instance.save(update_fields=["is_active"])
        record(
            self.request,
            "venue.suspend",
            instance,
            venue=instance,
            before=before,
            after=snapshot(instance),
            summary=f"Suspended {instance}",
        )

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        venue = self.get_object()
        before = snapshot(venue)
        venue.is_active = True
        venue.save(update_fields=["is_active"])
        record(
            request,
            "venue.activate",
            venue,
            venue=venue,
            before=before,
            after=snapshot(venue),
            summary=f"Activated {venue}",
        )
        return Response(PlatformVenueWriteSerializer(venue).data)

    @action(detail=True, methods=["post"], url_path="assign-owner")
    def assign_owner(self, request, pk=None):
        """Give a user ownership of this venue, creating the account if needed."""
        venue = self.get_object()
        phone = request.data.get("phone")
        if not phone:
            return Response(
                {"phone": ["Required."]}, status=status.HTTP_400_BAD_REQUEST
            )

        user = User.objects.by_phone(phone).first()
        created = False
        if not user:
            serializer = PlatformUserCreateSerializer(
                data={"phone": phone, "full_name": request.data.get("full_name", "")}
            )
            serializer.is_valid(raise_exception=True)
            user = serializer.save()
            created = True

        membership, _ = Membership.objects.update_or_create(
            user=user, venue=venue, defaults={"role": VenueRole.OWNER, "is_active": True}
        )
        record(
            request,
            "venue.assign_owner",
            venue,
            venue=venue,
            after=snapshot(membership),
            summary=f"Made {user} owner of {venue}"
            + (" (new account)" if created else ""),
        )
        return Response(
            {"user": PlatformUserSerializer(user).data, "created_account": created},
            status=status.HTTP_201_CREATED,
        )


class ImpersonateView(APIView):
    """Act as a venue owner, to fix their problem while on the phone with them.

    Returns a short-lived access token and no refresh token, so the session
    expires on its own and cannot be silently extended.
    """

    permission_classes = [IsPlatformAdmin]

    def post(self, request):
        s = ImpersonateSerializer(data=request.data)
        s.is_valid(raise_exception=True)

        venue = None
        if s.validated_data.get("user"):
            target = get_object_or_404(User, pk=s.validated_data["user"], is_active=True)
        else:
            venue = get_object_or_404(Venue, pk=s.validated_data["venue"])
            membership = (
                Membership.objects.filter(
                    venue=venue, role=VenueRole.OWNER, is_active=True, user__is_active=True
                )
                .select_related("user")
                .first()
            )
            if not membership:
                return Response(
                    {"venue": ["That venue has no active owner to act as."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            target = membership.user

        if target.is_platform_admin:
            # Impersonating another operator would let one admin act as another
            # with no trace of which one it really was.
            return Response(
                {"user": ["You cannot impersonate another platform admin."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        record(
            request,
            "user.impersonate",
            target,
            venue=venue,
            summary=(
                f"Started acting as {target}"
                + (f" at {venue}" if venue else "")
                + (f": {s.validated_data['reason']}" if s.validated_data.get("reason") else "")
            ),
        )
        return Response(impersonation_token(request.user, target))


class AuditEventViewSet(viewsets.ReadOnlyModelViewSet):
    """The log is append-only. Nothing edits or deletes an audit row."""

    permission_classes = [IsPlatformAdmin]
    serializer_class = AuditEventSerializer

    def get_queryset(self):
        qs = AuditEvent.objects.select_related("actor", "on_behalf_of", "venue")
        params = self.request.query_params
        if venue := params.get("venue"):
            qs = qs.filter(venue_id=venue)
        if actor := params.get("actor"):
            qs = qs.filter(actor_id=actor)
        if action_name := params.get("action"):
            qs = qs.filter(action__startswith=action_name)
        if target := params.get("target_type"):
            qs = qs.filter(target_type__iexact=target)
        return qs


class TicketViewSet(viewsets.ModelViewSet):
    """Support tickets.

    Platform staff see everything. Everyone else sees only their own, which is
    what makes this usable as the customer-facing grievance channel too.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = TicketSerializer

    @property
    def is_operator(self):
        user = self.request.user
        return user.is_platform_admin or user.platform_role == PlatformRole.SUPPORT

    def get_queryset(self):
        qs = Ticket.objects.select_related("opened_by", "venue", "assigned_to")
        if not self.is_operator:
            qs = qs.filter(opened_by=self.request.user)

        params = self.request.query_params
        if status_filter := params.get("status"):
            if status_filter == "open":
                qs = qs.filter(status__in=[TicketStatus.OPEN, TicketStatus.PENDING])
            else:
                qs = qs.filter(status=status_filter)
        if venue := params.get("venue"):
            qs = qs.filter(venue_id=venue)
        if assigned := params.get("assigned_to"):
            qs = qs.filter(assigned_to_id=assigned)
        return qs

    def get_serializer_class(self):
        return TicketDetailSerializer if self.action == "retrieve" else TicketSerializer

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "include_internal": self.is_operator}

    def perform_create(self, serializer):
        ticket = serializer.save(opened_by=self.request.user)
        if body := self.request.data.get("body"):
            TicketMessage.objects.create(
                ticket=ticket, author=self.request.user, body=body
            )
        record(self.request, "ticket.create", ticket, venue=ticket.venue,
               summary=f"Opened ticket: {ticket.subject}")

    def perform_update(self, serializer):
        if not self.is_operator:
            # The person who opened it can add messages, not reassign or reprioritise.
            serializer.save(
                subject=serializer.instance.subject, status=serializer.instance.status
            )
            return
        before = snapshot(serializer.instance)
        ticket = serializer.save()
        if ticket.status == TicketStatus.RESOLVED and not ticket.resolved_at:
            ticket.resolved_at = timezone.now()
            ticket.save(update_fields=["resolved_at"])
        record(
            self.request,
            "ticket.update",
            ticket,
            venue=ticket.venue,
            before=before,
            after=snapshot(ticket),
            summary=f"Updated ticket #{ticket.pk}",
        )

    @action(detail=True, methods=["post"])
    def reply(self, request, pk=None):
        ticket = self.get_object()
        s = TicketMessageSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        # Only operators can leave internal notes.
        internal = bool(s.validated_data.get("is_internal")) and self.is_operator
        message = TicketMessage.objects.create(
            ticket=ticket,
            author=request.user,
            body=s.validated_data["body"],
            is_internal=internal,
        )
        ticket.save(update_fields=["updated_at"])
        return Response(
            TicketMessageSerializer(message).data, status=status.HTTP_201_CREATED
        )
