from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.accounts.validators import normalize_phone

from .models import ConductRecord


class RecordSerializer(serializers.ModelSerializer):
    venue_name = serializers.CharField(source="venue.name", read_only=True, default="")
    scope = serializers.CharField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)
    reason_label = serializers.CharField(source="get_reason_display", read_only=True)

    class Meta:
        model = ConductRecord
        fields = (
            "id",
            "venue",
            "venue_name",
            "scope",
            "phone",
            "severity",
            "reason",
            "reason_label",
            "note",
            "expires_at",
            "lifted_at",
            "is_active",
            "created_at",
        )
        read_only_fields = ("id", "venue", "venue_name", "scope", "lifted_at",
                            "is_active", "reason_label", "created_at")

    def validate_phone(self, value):
        try:
            return normalize_phone(value)
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.messages)

    def validate(self, attrs):
        instance = self.instance or ConductRecord()
        for key, value in attrs.items():
            setattr(instance, key, value)
        try:
            instance.clean()
        except DjangoValidationError as e:
            raise serializers.ValidationError(
                e.message_dict if hasattr(e, "message_dict") else e.messages
            )
        return attrs
