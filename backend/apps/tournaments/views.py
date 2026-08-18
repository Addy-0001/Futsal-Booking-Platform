from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import Perm
from apps.accounts.permissions import HasVenuePermission
from apps.venues.models import Court

from .models import Match, MatchStatus, Team, TeamStatus, Tournament, TournamentStatus
from .serializers import (
    MatchSerializer,
    ResultSerializer,
    ScheduleSerializer,
    TeamSerializer,
    TournamentDetailSerializer,
    TournamentEntrySerializer,
    TournamentSerializer,
)
from .services import (
    auto_schedule,
    generate_fixtures,
    generate_knockout,
    hold_court,
    record_result,
    release_court,
)

PUBLIC_STATUSES = (
    TournamentStatus.OPEN,
    TournamentStatus.CLOSED,
    TournamentStatus.RUNNING,
    TournamentStatus.FINISHED,
)


def as_400(error):
    return Response(
        error.message_dict if hasattr(error, "message_dict") else {"detail": error.messages},
        status=status.HTTP_400_BAD_REQUEST,
    )


class PublicTournamentViewSet(viewsets.ReadOnlyModelViewSet):
    """Browsing and entering tournaments, from the public site.

    Drafts are hidden: a venue setting one up should not have it discovered.
    """

    permission_classes = [AllowAny]
    lookup_field = "slug"

    def get_queryset(self):
        qs = (
            Tournament.objects.filter(status__in=PUBLIC_STATUSES, venue__is_active=True)
            .select_related("venue", "sport")
            .prefetch_related("teams", "matches__home", "matches__away", "matches__court")
        )
        params = self.request.query_params
        if venue := params.get("venue"):
            qs = qs.filter(venue__slug=venue)
        if params.get("open") == "true":
            qs = qs.filter(status=TournamentStatus.OPEN)
        return qs

    def get_serializer_class(self):
        return (
            TournamentDetailSerializer if self.action == "retrieve" else TournamentSerializer
        )

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def enter(self, request, slug=None):
        """Register a team. Lands as pending until the venue approves it."""
        tournament = self.get_object()
        if not tournament.is_open_for_entries:
            return Response(
                {"detail": "Entries for this tournament are closed."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        s = TournamentEntrySerializer(data=request.data)
        s.is_valid(raise_exception=True)

        if Team.objects.filter(tournament=tournament, name=s.validated_data["name"]).exists():
            return Response(
                {"name": ["A team with that name has already entered."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        team = Team.objects.create(
            tournament=tournament,
            registered_by=request.user,
            status=TeamStatus.PENDING,
            # Seeds are set by the organiser later; registration order is the default.
            seed=tournament.teams.count(),
            **s.validated_data,
        )
        return Response(
            {"detail": "Entered. The venue will confirm.", "team": team.id},
            status=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["get"], permission_classes=[IsAuthenticated])
    def mine(self, request):
        """Tournaments this player has entered, and where each entry stands."""
        teams = (
            Team.objects.filter(registered_by=request.user)
            .select_related("tournament__venue")
            .order_by("-created_at")
        )
        return Response(
            [
                {
                    "team": t.id,
                    "team_name": t.name,
                    "status": t.status,
                    "fee_outstanding": t.fee_outstanding,
                    "tournament": TournamentSerializer(t.tournament).data,
                }
                for t in teams
            ]
        )


class VenueTournamentViewSet(viewsets.ModelViewSet):
    """Running tournaments, from the venue admin panel."""

    permission_classes = [HasVenuePermission]
    required_permission = Perm.TOURNAMENT_MANAGE

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def get_queryset(self):
        return (
            Tournament.objects.filter(venue_id=self.kwargs["venue_id"])
            .select_related("venue", "sport")
            .prefetch_related("teams", "matches__home", "matches__away", "matches__court")
        )

    def get_serializer_class(self):
        return (
            TournamentDetailSerializer
            if self.action in ("retrieve", "generate", "generate_knockout", "schedule")
            else TournamentSerializer
        )

    def get_serializer_context(self):
        # Staff see captain phones and fee state; the public does not.
        return {**super().get_serializer_context(), "staff_view": True}

    def perform_create(self, serializer):
        serializer.save(
            venue_id=self.kwargs["venue_id"], created_by=self.request.user
        )

    def perform_destroy(self, instance):
        # Release any court time before the fixtures disappear with it.
        for match in instance.matches.select_related("booking"):
            release_court(match)
        instance.delete()

    @action(detail=True, methods=["post"])
    def generate(self, request, venue_id=None, pk=None):
        """Build the bracket or the league fixtures from the accepted teams."""
        tournament = self.get_object()
        try:
            count = generate_fixtures(tournament)
        except DjangoValidationError as e:
            return as_400(e)
        tournament.refresh_from_db()
        return Response(
            {
                "created": count,
                "tournament": TournamentDetailSerializer(
                    tournament, context=self.get_serializer_context()
                ).data,
            }
        )

    @action(detail=True, methods=["post"], url_path="generate-knockout")
    def generate_knockout(self, request, venue_id=None, pk=None):
        """Draw the bracket from the finished group tables."""
        tournament = self.get_object()
        try:
            count = generate_knockout(tournament)
        except DjangoValidationError as e:
            return as_400(e)
        tournament.refresh_from_db()
        return Response(
            {
                "created": count,
                "tournament": TournamentDetailSerializer(
                    tournament, context=self.get_serializer_context()
                ).data,
            }
        )

    @action(detail=True, methods=["post"])
    def schedule(self, request, venue_id=None, pk=None):
        """Lay unscheduled fixtures onto free slots. A proposal, still editable."""
        tournament = self.get_object()
        s = ScheduleSerializer(data=request.data)
        s.is_valid(raise_exception=True)

        courts = list(
            Court.objects.filter(
                pk__in=s.validated_data["courts"], venue_id=venue_id, is_active=True
            )
        )
        if not courts:
            return Response(
                {"courts": ["None of those courts belong to this venue."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            placed = auto_schedule(tournament, courts, s.validated_data.get("start_day"))
        except DjangoValidationError as e:
            return as_400(e)

        tournament.refresh_from_db()
        unplaced = tournament.matches.filter(booking__isnull=True, status=MatchStatus.SCHEDULED)
        return Response(
            {
                "placed": placed,
                # Surfaced rather than swallowed: a tournament that will not fit
                # in its own dates is something the organiser must see.
                "unplaced": unplaced.count(),
                "tournament": TournamentDetailSerializer(
                    tournament, context=self.get_serializer_context()
                ).data,
            }
        )


class VenueTeamViewSet(viewsets.ModelViewSet):
    """Entries, and approving them."""

    permission_classes = [HasVenuePermission]
    serializer_class = TeamSerializer
    required_permission = Perm.TOURNAMENT_MANAGE

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def get_queryset(self):
        qs = Team.objects.filter(tournament__venue_id=self.kwargs["venue_id"])
        if tournament := self.request.query_params.get("tournament"):
            qs = qs.filter(tournament_id=tournament)
        return qs.select_related("tournament")

    def perform_create(self, serializer):
        """A walk-up team entered at the counter is accepted on the spot."""
        tournament = get_object_or_404(
            Tournament,
            pk=self.request.data.get("tournament"),
            venue_id=self.kwargs["venue_id"],
        )
        serializer.save(
            tournament=tournament,
            status=TeamStatus.ACCEPTED,
            seed=tournament.teams.count(),
        )

    @action(detail=True, methods=["post"])
    def decide(self, request, venue_id=None, pk=None):
        """Approve or reject a public entry."""
        team = self.get_object()
        decision = request.data.get("status")
        if decision not in (TeamStatus.ACCEPTED, TeamStatus.REJECTED):
            return Response(
                {"status": ["Accept or reject."]}, status=status.HTTP_400_BAD_REQUEST
            )

        if decision == TeamStatus.ACCEPTED:
            accepted = team.tournament.accepted_teams.count()
            if accepted >= team.tournament.max_teams:
                return Response(
                    {"detail": "This tournament is already full."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        team.status = decision
        team.note = request.data.get("note", team.note)
        team.save(update_fields=["status", "note"])
        return Response(TeamSerializer(team).data)

    @action(detail=True, methods=["post"], url_path="record-fee")
    def record_fee(self, request, venue_id=None, pk=None):
        """Take entry money. Tracked on the team, not the booking ledger, because
        an entry fee is not tied to any one slot."""
        team = self.get_object()
        from decimal import Decimal, InvalidOperation

        try:
            amount = Decimal(str(request.data.get("amount", 0))).quantize(Decimal("0.01"))
        except (TypeError, ValueError, InvalidOperation):
            return Response(
                {"amount": ["Enter an amount."]}, status=status.HTTP_400_BAD_REQUEST
            )
        if amount <= 0:
            return Response(
                {"amount": ["Enter an amount greater than zero."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        team.amount_paid += amount
        team.save(update_fields=["amount_paid"])
        return Response(TeamSerializer(team).data)


class VenueMatchViewSet(viewsets.ModelViewSet):
    """Fixtures: results, and moving a match to another court or time."""

    permission_classes = [HasVenuePermission]
    serializer_class = MatchSerializer
    required_permission = Perm.TOURNAMENT_MANAGE
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_venue_id(self, request):
        return self.kwargs["venue_id"]

    def get_queryset(self):
        qs = Match.objects.filter(tournament__venue_id=self.kwargs["venue_id"])
        if tournament := self.request.query_params.get("tournament"):
            qs = qs.filter(tournament_id=tournament)
        return qs.select_related("home", "away", "court", "tournament")

    @action(detail=True, methods=["post"])
    def result(self, request, venue_id=None, pk=None):
        match = self.get_object()
        s = ResultSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            record_result(
                match,
                s.validated_data["home_score"],
                s.validated_data["away_score"],
                s.validated_data["status"],
            )
        except DjangoValidationError as e:
            return as_400(e)
        match.refresh_from_db()
        return Response(MatchSerializer(match).data)

    @action(detail=True, methods=["post"])
    def move(self, request, venue_id=None, pk=None):
        """Put a match on a different court or at a different time."""
        match = self.get_object()
        court = get_object_or_404(
            Court, pk=request.data.get("court"), venue_id=venue_id, is_active=True
        )
        starts_at = request.data.get("starts_at")
        if not starts_at:
            return Response(
                {"starts_at": ["Required."]}, status=status.HTTP_400_BAD_REQUEST
            )

        from django.utils.dateparse import parse_datetime

        parsed = parse_datetime(starts_at)
        if parsed is None:
            return Response(
                {"starts_at": ["Use an ISO datetime."]}, status=status.HTTP_400_BAD_REQUEST
            )

        try:
            hold_court(match, court, parsed)
        except DjangoValidationError as e:
            return as_400(e)

        match.refresh_from_db()
        return Response(MatchSerializer(match).data)

    @action(detail=True, methods=["post"], url_path="release")
    def release(self, request, venue_id=None, pk=None):
        match = self.get_object()
        release_court(match)
        match.refresh_from_db()
        return Response(MatchSerializer(match).data)
