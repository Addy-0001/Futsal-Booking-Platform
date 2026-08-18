from rest_framework import serializers

from .models import FreeAgent, GameJoin, GameListing, JoinStatus


def visible_phone(context, phone):
    """Contact details are for signed-in players only.

    The host's number is meant to be on the listing, but putting it in an
    anonymous response would hand it to scrapers and search engines. Signing in
    is a low bar for a real player and a high one for a bot.
    """
    request = context.get("request")
    if request and request.user and request.user.is_authenticated:
        return phone
    return ""


class JoinSerializer(serializers.ModelSerializer):
    player_name = serializers.SerializerMethodField()
    player_phone = serializers.SerializerMethodField()

    class Meta:
        model = GameJoin
        fields = ("id", "player", "player_name", "player_phone", "status", "message",
                  "created_at")
        read_only_fields = fields

    def get_player_name(self, obj):
        return obj.player.full_name or obj.player.phone

    def get_player_phone(self, obj):
        # Only the host of this game, or the player themselves, gets a number.
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return ""
        if request.user.id in (obj.player_id, obj.listing.host_id):
            return obj.player.phone
        return ""


class ListingSerializer(serializers.ModelSerializer):
    host_name = serializers.SerializerMethodField()
    host_phone = serializers.SerializerMethodField()
    venue_name = serializers.CharField(source="venue.name", read_only=True, default="")
    venue_slug = serializers.CharField(source="venue.slug", read_only=True, default="")
    sport_name = serializers.CharField(source="sport.name", read_only=True)
    where = serializers.CharField(read_only=True)
    spots_taken = serializers.IntegerField(read_only=True)
    spots_left = serializers.IntegerField(read_only=True)
    is_joinable = serializers.BooleanField(read_only=True)
    my_join = serializers.SerializerMethodField()

    class Meta:
        model = GameListing
        fields = (
            "id",
            "host",
            "host_name",
            "host_phone",
            "title",
            "sport",
            "sport_name",
            "venue",
            "venue_name",
            "venue_slug",
            "area",
            "where",
            "starts_at",
            "duration_minutes",
            "spots_needed",
            "spots_taken",
            "spots_left",
            "level",
            "cost_per_head",
            "notes",
            "join_policy",
            "status",
            "is_joinable",
            "my_join",
            "created_at",
        )
        read_only_fields = ("id", "host", "status", "created_at")

    def get_host_name(self, obj):
        return obj.host.full_name or obj.host.phone

    def get_host_phone(self, obj):
        return visible_phone(self.context, obj.host.phone)

    def get_my_join(self, obj):
        """Where the viewer stands on this game, so the button can say the right thing."""
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return None
        entry = next(
            (j for j in obj.joins.all() if j.player_id == request.user.id), None
        )
        return {"id": entry.id, "status": entry.status} if entry else None

    def validate(self, attrs):
        venue = attrs.get("venue") or getattr(self.instance, "venue", None)
        area = attrs.get("area") or getattr(self.instance, "area", "")
        if not venue and not area:
            raise serializers.ValidationError(
                {"area": "Say where the game is, either a venue or an area."}
            )
        return attrs


class ListingDetailSerializer(ListingSerializer):
    players = serializers.SerializerMethodField()

    class Meta(ListingSerializer.Meta):
        fields = ListingSerializer.Meta.fields + ("players",)

    def get_players(self, obj):
        # Everyone sees who is in. Only the host sees who is waiting.
        request = self.context.get("request")
        is_host = (
            request and request.user.is_authenticated and request.user.id == obj.host_id
        )
        statuses = (
            [JoinStatus.JOINED, JoinStatus.PENDING] if is_host else [JoinStatus.JOINED]
        )
        joins = [j for j in obj.joins.all() if j.status in statuses]
        return JoinSerializer(joins, many=True, context=self.context).data


class FreeAgentSerializer(serializers.ModelSerializer):
    player_name = serializers.SerializerMethodField()
    player_phone = serializers.SerializerMethodField()
    sport_names = serializers.SerializerMethodField()

    class Meta:
        model = FreeAgent
        fields = (
            "id",
            "player",
            "player_name",
            "player_phone",
            "sports",
            "sport_names",
            "areas",
            "availability",
            "position",
            "level",
            "note",
            "is_active",
            "updated_at",
        )
        read_only_fields = ("id", "player", "updated_at")

    def get_player_name(self, obj):
        return obj.player.full_name or obj.player.phone

    def get_player_phone(self, obj):
        # Same rule as a listing: a free agent posted their number to be called.
        return visible_phone(self.context, obj.player.phone)

    def get_sport_names(self, obj):
        return [s.name for s in obj.sports.all()]
