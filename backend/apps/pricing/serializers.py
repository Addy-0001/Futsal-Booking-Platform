from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import Holiday, PriceRule, RuleKind
from .payments import Payment


class HolidaySerializer(serializers.ModelSerializer):
    class Meta:
        model = Holiday
        fields = ("id", "date", "name")


class PriceRuleSerializer(serializers.ModelSerializer):
    court_name = serializers.CharField(source="court.name", read_only=True)
    summary = serializers.SerializerMethodField()

    class Meta:
        model = PriceRule
        fields = (
            "id",
            "name",
            "kind",
            "applies_on",
            "weekdays",
            "starts_at",
            "ends_at",
            "amount",
            "multiplier",
            "court",
            "court_name",
            "is_active",
            "summary",
        )

    def get_summary(self, obj):
        """One line a venue owner can read back without decoding the fields."""
        when = {
            "always": "Every day",
            "holiday": "Public holidays",
            "weekdays": ", ".join(
                ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][d]
                for d in sorted(obj.weekdays or [])
            ),
        }[obj.applies_on]

        if obj.starts_at:
            when += f", {obj.starts_at:%H:%M} to {obj.ends_at:%H:%M}"

        if obj.kind == RuleKind.SURCHARGE:
            what = f"{obj.multiplier:g}x the base rate"
        elif obj.kind == RuleKind.OVERRIDE:
            what = f"Rs. {obj.amount:,.0f} an hour flat, ignoring surcharges"
        else:
            what = f"Rs. {obj.amount:,.0f} an hour"

        where = obj.court.name if obj.court_id else "all courts"
        return f"{when} - {what} ({where})"

    def validate(self, attrs):
        # Run the model's own clean() so the API and the admin agree.
        instance = PriceRule(**{**self._current(), **attrs})
        instance.venue = self.context["venue"]
        try:
            instance.clean()
        except DjangoValidationError as e:
            raise serializers.ValidationError(
                e.message_dict if hasattr(e, "message_dict") else e.messages
            )
        return attrs

    def _current(self):
        if not self.instance:
            return {}
        return {
            f: getattr(self.instance, f)
            for f in (
                "name",
                "kind",
                "applies_on",
                "weekdays",
                "starts_at",
                "ends_at",
                "amount",
                "multiplier",
                "court",
                "is_active",
            )
        }

    def create(self, validated):
        return PriceRule.objects.create(venue=self.context["venue"], **validated)


class PaymentSerializer(serializers.ModelSerializer):
    recorded_by_name = serializers.SerializerMethodField()
    is_refund = serializers.BooleanField(read_only=True)

    class Meta:
        model = Payment
        fields = (
            "id",
            "booking",
            "amount",
            "method",
            "is_advance",
            "is_refund",
            "note",
            "recorded_by_name",
            "recorded_at",
        )
        read_only_fields = ("id", "recorded_by_name", "recorded_at")

    def validate_amount(self, value):
        # Venue staff record money taken. Refunds are a platform action, so the
        # counter cannot quietly reverse a payment.
        if value <= 0:
            raise serializers.ValidationError("Enter an amount greater than zero.")
        return value

    def get_recorded_by_name(self, obj):
        if not obj.recorded_by:
            return ""
        return obj.recorded_by.full_name or obj.recorded_by.phone


class QuerySerializer(serializers.Serializer):
    """Params for the price preview endpoint."""

    court = serializers.IntegerField()
    start_at = serializers.DateTimeField()
    end_at = serializers.DateTimeField()
