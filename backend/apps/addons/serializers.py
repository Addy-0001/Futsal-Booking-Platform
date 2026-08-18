from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import AddOn, BookingAddOn


class AddOnSerializer(serializers.ModelSerializer):
    label = serializers.CharField(read_only=True)
    sport_name = serializers.CharField(source="sport.name", read_only=True, default="")
    venue_name = serializers.CharField(source="venue.name", read_only=True)

    class Meta:
        model = AddOn
        fields = (
            "id",
            "venue",
            "venue_name",
            "sport",
            "sport_name",
            "name",
            "label",
            "description",
            "price",
            "unit",
            "max_per_booking",
            "is_active",
            "sort_order",
        )
        # Venue comes from the URL on the venue-scoped endpoint, never the payload.
        read_only_fields = ("id", "label", "venue_name", "sport_name")

    def validate(self, attrs):
        """Run the model's own rules, which DRF would otherwise skip."""
        instance = self.instance or AddOn()
        for key, value in attrs.items():
            setattr(instance, key, value)
        try:
            instance.clean()
        except DjangoValidationError as e:
            raise serializers.ValidationError(
                e.message_dict if hasattr(e, "message_dict") else e.messages
            )
        return attrs


class VenueAddOnSerializer(AddOnSerializer):
    class Meta(AddOnSerializer.Meta):
        read_only_fields = AddOnSerializer.Meta.read_only_fields + ("venue",)


class LineSerializer(serializers.ModelSerializer):
    line_total = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = BookingAddOn
        fields = ("id", "addon", "name_at_time", "quantity", "unit_price", "line_total")
        read_only_fields = fields


class OrderSerializer(serializers.Serializer):
    """The basket a caller believes is current. Replaces whatever is on the booking."""

    addons = serializers.ListField(child=serializers.DictField(), allow_empty=True)
