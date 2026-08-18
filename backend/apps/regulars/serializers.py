from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.accounts.validators import normalize_phone

from .models import RegularBooking, RegularWeek


class RegularWeekSerializer(serializers.ModelSerializer):
    is_skipped = serializers.BooleanField(read_only=True)
    booking_status = serializers.CharField(
        source="booking.status", read_only=True, default=""
    )
    price = serializers.DecimalField(
        max_digits=10, decimal_places=2, read_only=True, allow_null=True
    )

    class Meta:
        model = RegularWeek
        fields = ("id", "on_date", "booking", "booking_status", "price", "skipped_reason",
                  "is_skipped")
        read_only_fields = fields


class RegularSerializer(serializers.ModelSerializer):
    who = serializers.CharField(read_only=True)
    weekday_name = serializers.CharField(source="get_weekday_display", read_only=True)
    court_name = serializers.CharField(source="court.name", read_only=True)
    venue_name = serializers.CharField(source="court.venue.name", read_only=True)
    venue_slug = serializers.CharField(source="court.venue.slug", read_only=True)
    skipped_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = RegularBooking
        fields = (
            "id",
            "court",
            "court_name",
            "venue_name",
            "venue_slug",
            "user",
            "who",
            "guest_name",
            "guest_phone",
            "weekday",
            "weekday_name",
            "start_time",
            "end_time",
            "starts_on",
            "status",
            "rate",
            "message",
            "decision_note",
            "decided_at",
            "skipped_count",
            "created_at",
        )
        read_only_fields = (
            "id",
            "user",
            "who",
            "status",
            "rate",
            "decision_note",
            "decided_at",
            "skipped_count",
            "created_at",
        )

    def validate_guest_phone(self, value):
        if not value:
            return value
        try:
            return normalize_phone(value)
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.messages)


class RegularDetailSerializer(RegularSerializer):
    weeks = RegularWeekSerializer(many=True, read_only=True)

    class Meta(RegularSerializer.Meta):
        fields = RegularSerializer.Meta.fields + ("weeks",)


class PublicRegularSerializer(RegularSerializer):
    """What a player sees about their own regular. No contact details of others."""

    weeks = serializers.SerializerMethodField()

    class Meta(RegularSerializer.Meta):
        fields = (
            "id",
            "court",
            "court_name",
            "venue_name",
            "venue_slug",
            "weekday",
            "weekday_name",
            "start_time",
            "end_time",
            "starts_on",
            "status",
            "rate",
            "message",
            "decision_note",
            "skipped_count",
            "weeks",
            "created_at",
        )

    def get_weeks(self, obj):
        from django.utils import timezone

        upcoming = [w for w in obj.weeks.all() if w.on_date >= timezone.localdate()]
        return RegularWeekSerializer(upcoming, many=True).data


class RequestSerializer(serializers.Serializer):
    """A player asking a venue for a standing slot."""

    court = serializers.IntegerField()
    weekday = serializers.IntegerField(min_value=0, max_value=6)
    start_time = serializers.TimeField()
    end_time = serializers.TimeField()
    starts_on = serializers.DateField(required=False)
    message = serializers.CharField(required=False, allow_blank=True, max_length=300)


class DecisionSerializer(serializers.Serializer):
    rate = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, allow_null=True, min_value=0
    )
    reason = serializers.CharField(required=False, allow_blank=True, max_length=300)
