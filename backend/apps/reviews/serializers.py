from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import Review


class ReviewSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(read_only=True)
    venue_name = serializers.CharField(source="venue.name", read_only=True)
    venue_slug = serializers.CharField(source="venue.slug", read_only=True)
    court_name = serializers.CharField(source="booking.court.name", read_only=True)
    played_at = serializers.DateTimeField(source="booking.start_at", read_only=True)

    class Meta:
        model = Review
        fields = (
            "id",
            "booking",
            "venue",
            "venue_name",
            "venue_slug",
            "court_name",
            "played_at",
            "author_name",
            "rating",
            "court_quality",
            "lighting",
            "facilities",
            "comment",
            "status",
            "hidden_reason",
            "reply",
            "replied_at",
            "created_at",
        )
        read_only_fields = (
            "id",
            "venue",
            "author_name",
            "status",
            "hidden_reason",
            "reply",
            "replied_at",
            "created_at",
        )

    def validate(self, attrs):
        instance = self.instance or Review()
        for key, value in attrs.items():
            setattr(instance, key, value)
        if instance.booking_id:
            instance.venue = instance.booking.court.venue
        try:
            instance.clean()
        except DjangoValidationError as e:
            raise serializers.ValidationError(
                e.message_dict if hasattr(e, "message_dict") else e.messages
            )
        return attrs


class PublicReviewSerializer(ReviewSerializer):
    """What the venue page shows. No booking id, no moderation state."""

    class Meta(ReviewSerializer.Meta):
        fields = (
            "id",
            "court_name",
            "played_at",
            "author_name",
            "rating",
            "court_quality",
            "lighting",
            "facilities",
            "comment",
            "reply",
            "replied_at",
            "created_at",
        )


class ReplySerializer(serializers.Serializer):
    reply = serializers.CharField(max_length=1000, allow_blank=True)


class HideSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=200, allow_blank=True, required=False)
