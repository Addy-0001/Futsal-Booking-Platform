from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.accounts.validators import normalize_phone

from .models import Format, Match, Team, TeamStatus, Tournament
from .services import champion, group_tables, standings


class TeamSerializer(serializers.ModelSerializer):
    fee_outstanding = serializers.DecimalField(
        max_digits=10, decimal_places=2, read_only=True
    )
    group_name = serializers.CharField(source="group.name", read_only=True, default="")

    class Meta:
        model = Team
        fields = (
            "id",
            "tournament",
            "name",
            "captain_name",
            "captain_phone",
            "roster",
            "status",
            "seed",
            "group",
            "group_name",
            "amount_paid",
            "fee_outstanding",
            "note",
            "created_at",
        )
        read_only_fields = ("id", "tournament", "fee_outstanding", "group_name", "created_at")

    def validate_captain_phone(self, value):
        try:
            return normalize_phone(value)
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.messages)


class PublicTeamSerializer(serializers.ModelSerializer):
    """What the public sees. Never the captain's phone number."""

    group_name = serializers.CharField(source="group.name", read_only=True, default="")

    class Meta:
        model = Team
        fields = ("id", "name", "status", "seed", "group", "group_name")


class MatchSerializer(serializers.ModelSerializer):
    home_name = serializers.CharField(source="home.name", read_only=True, default="")
    away_name = serializers.CharField(source="away.name", read_only=True, default="")
    court_name = serializers.CharField(source="court.name", read_only=True, default="")
    group_name = serializers.CharField(source="group.name", read_only=True, default="")
    is_bye = serializers.BooleanField(read_only=True)
    winner = serializers.SerializerMethodField()

    class Meta:
        model = Match
        fields = (
            "id",
            "round_number",
            "order",
            "group",
            "group_name",
            "home",
            "home_name",
            "away",
            "away_name",
            "court",
            "court_name",
            "starts_at",
            "status",
            "home_score",
            "away_score",
            "is_bye",
            "winner",
            "note",
        )
        read_only_fields = (
            "id",
            "round_number",
            "order",
            "group",
            "group_name",
            "is_bye",
            "winner",
        )

    def get_winner(self, obj):
        w = obj.winner
        return w.id if w else None


class TournamentSerializer(serializers.ModelSerializer):
    venue_name = serializers.CharField(source="venue.name", read_only=True)
    venue_slug = serializers.CharField(source="venue.slug", read_only=True)
    sport_name = serializers.CharField(source="sport.name", read_only=True)
    team_count = serializers.SerializerMethodField()
    is_open_for_entries = serializers.BooleanField(read_only=True)

    class Meta:
        model = Tournament
        fields = (
            "id",
            "venue",
            "venue_name",
            "venue_slug",
            "sport",
            "sport_name",
            "name",
            "slug",
            "format",
            "status",
            "description",
            "starts_on",
            "ends_on",
            "registration_closes_on",
            "entry_fee",
            "max_teams",
            "match_minutes",
            "rounds",
            "group_count",
            "qualifiers_per_group",
            "team_count",
            "is_open_for_entries",
            "created_at",
        )
        # Venue comes from the URL, never the payload: a venue-scoped endpoint
        # must not be able to create a tournament somewhere else.
        read_only_fields = ("id", "slug", "venue", "created_at")

    def get_team_count(self, obj):
        return obj.teams.filter(status=TeamStatus.ACCEPTED).count()

    def validate(self, attrs):
        """Run the model's own rules, which DRF would otherwise skip.

        Group counts and qualifier counts have to agree with each other, and that
        check belongs on the model where every caller gets it.
        """
        instance = self.instance or Tournament()
        for key, value in attrs.items():
            setattr(instance, key, value)
        try:
            instance.clean()
        except DjangoValidationError as e:
            raise serializers.ValidationError(
                e.message_dict if hasattr(e, "message_dict") else e.messages
            )
        return attrs


class TournamentDetailSerializer(TournamentSerializer):
    """Adds everything a bracket or table needs, in one request."""

    teams = serializers.SerializerMethodField()
    matches = serializers.SerializerMethodField()
    table = serializers.SerializerMethodField()
    groups = serializers.SerializerMethodField()
    knockout_ready = serializers.SerializerMethodField()
    winner = serializers.SerializerMethodField()
    fee_expected = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    fee_collected = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta(TournamentSerializer.Meta):
        fields = TournamentSerializer.Meta.fields + (
            "teams",
            "matches",
            "table",
            "groups",
            "knockout_ready",
            "winner",
            "fee_expected",
            "fee_collected",
        )

    def get_teams(self, obj):
        # Staff see contact details and money; the public sees names.
        if self.context.get("staff_view"):
            return TeamSerializer(obj.teams.all(), many=True).data
        return PublicTeamSerializer(
            obj.teams.filter(status=TeamStatus.ACCEPTED), many=True
        ).data

    def get_matches(self, obj):
        return MatchSerializer(
            obj.matches.select_related("home", "away", "court"), many=True
        ).data

    def get_table(self, obj):
        return standings(obj) if obj.format == Format.LEAGUE else []

    def get_groups(self, obj):
        return group_tables(obj) if obj.format == Format.GROUPS else []

    def get_knockout_ready(self, obj):
        """Whether the Generate knockout action should be offered.

        True once every group match is played and no bracket has been drawn yet.
        """
        if obj.format != Format.GROUPS or not obj.groups.exists():
            return False
        if obj.matches.filter(group__isnull=True).exists():
            return False
        return not obj.matches.filter(group__isnull=False, status="scheduled").exists()

    def get_winner(self, obj):
        w = champion(obj)
        return {"id": w.id, "name": w.name} if w else None


class TournamentEntrySerializer(serializers.Serializer):
    """A player registering their own team from the public site."""

    name = serializers.CharField(max_length=120)
    captain_name = serializers.CharField(max_length=120)
    captain_phone = serializers.CharField(max_length=20)
    roster = serializers.CharField(required=False, allow_blank=True)

    def validate_captain_phone(self, value):
        try:
            return normalize_phone(value)
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.messages)


class ResultSerializer(serializers.Serializer):
    home_score = serializers.IntegerField(min_value=0)
    away_score = serializers.IntegerField(min_value=0)
    status = serializers.ChoiceField(
        choices=["played", "walkover"], required=False, default="played"
    )


class ScheduleSerializer(serializers.Serializer):
    courts = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)
    start_day = serializers.DateField(required=False)
