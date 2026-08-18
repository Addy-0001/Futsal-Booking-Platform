from rest_framework import serializers

from .models import WaitlistEntry


class EntrySerializer(serializers.ModelSerializer):
    court_name = serializers.CharField(source="court.name", read_only=True)
    venue_name = serializers.CharField(source="court.venue.name", read_only=True)
    venue_slug = serializers.CharField(source="court.venue.slug", read_only=True)
    who = serializers.SerializerMethodField()
    is_open = serializers.BooleanField(read_only=True)

    class Meta:
        model = WaitlistEntry
        fields = (
            "id",
            "court",
            "court_name",
            "venue_name",
            "venue_slug",
            "user",
            "who",
            "start_at",
            "end_at",
            "status",
            "is_open",
            "notified_at",
            "created_at",
        )
        read_only_fields = fields

    def get_who(self, obj):
        return obj.user.full_name or obj.user.phone


class JoinSerializer(serializers.Serializer):
    court = serializers.IntegerField()
    start_at = serializers.DateTimeField()
    end_at = serializers.DateTimeField()
