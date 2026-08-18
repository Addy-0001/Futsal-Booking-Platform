from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers

from apps.accounts.validators import normalize_phone
from apps.venues.models import Court

from .models import BlockedSlot, Booking, Source, Status
from .services import create_booking


class SlotSerializer(serializers.Serializer):
    start_at = serializers.DateTimeField()
    end_at = serializers.DateTimeField()
    is_available = serializers.BooleanField()
    reason = serializers.CharField(allow_null=True)
    held_by = serializers.CharField(allow_null=True)
    booking_id = serializers.IntegerField(allow_null=True)
    price = serializers.DecimalField(max_digits=10, decimal_places=2, allow_null=True)


class BookingSerializer(serializers.ModelSerializer):
    court_name = serializers.CharField(source="court.name", read_only=True)
    venue_name = serializers.CharField(source="court.venue.name", read_only=True)
    venue_slug = serializers.CharField(source="court.venue.slug", read_only=True)
    sport_name = serializers.CharField(source="court.sport.name", read_only=True)
    who = serializers.CharField(read_only=True)
    amount_paid = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    balance = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    payment_status = serializers.CharField(read_only=True)
    payments = serializers.SerializerMethodField()
    addons = serializers.SerializerMethodField()
    addons_total = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    total_due = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = Booking
        fields = (
            "id",
            "court",
            "court_name",
            "venue_name",
            "venue_slug",
            "sport_name",
            "start_at",
            "end_at",
            "status",
            "source",
            "who",
            "guest_name",
            "guest_phone",
            "notes",
            "price",
            "price_breakdown",
            "advance_due",
            "amount_paid",
            "balance",
            "payment_status",
            "payments",
            "addons",
            "addons_total",
            "total_due",
            "created_at",
        )
        read_only_fields = fields

    def get_payments(self, obj):
        from apps.pricing.serializers import PaymentSerializer

        return PaymentSerializer(obj.payments.all(), many=True).data

    def get_addons(self, obj):
        from apps.addons.serializers import LineSerializer

        return LineSerializer(obj.addon_lines.all(), many=True).data


class BookingCreateSerializer(serializers.Serializer):
    """Shared by the public site and the admin panel.

    `as_staff` widens what the caller may set: a walk-in name, a booking made on
    someone else's behalf, and backdating for a game already played.
    """

    court = serializers.PrimaryKeyRelatedField(queryset=Court.objects.all())
    start_at = serializers.DateTimeField()
    end_at = serializers.DateTimeField()
    notes = serializers.CharField(required=False, allow_blank=True)
    guest_name = serializers.CharField(required=False, allow_blank=True, max_length=120)
    guest_phone = serializers.CharField(required=False, allow_blank=True, max_length=20)
    # Bibs, boots, water. Ordered with the booking so the player sees one total.
    addons = serializers.ListField(child=serializers.DictField(), required=False)

    def __init__(self, *args, as_staff=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.as_staff = as_staff
        if not as_staff:
            self.fields.pop("guest_name")
            self.fields.pop("guest_phone")

    def validate_guest_phone(self, value):
        if not value:
            return ""
        try:
            return normalize_phone(value)
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.messages)

    def create(self, validated):
        request = self.context["request"]
        court = validated.pop("court")
        start, end = validated.pop("start_at"), validated.pop("end_at")
        addons = validated.pop("addons", None)

        # A staff-made booking with a guest name belongs to the venue, not to
        # the staff member who typed it in.
        owner = None if (self.as_staff and validated.get("guest_name")) else request.user

        try:
            # One transaction: a basket the catalogue rejects must not leave a
            # booking behind with half an order on it.
            with transaction.atomic():
                booking = create_booking(
                    court,
                    start,
                    end,
                    user=owner,
                    created_by=request.user,
                    source=Source.COUNTER if self.as_staff else Source.ONLINE,
                    **validated,
                )
                if addons:
                    from apps.addons.services import set_order

                    set_order(booking, addons, allow_past=self.as_staff)
        except DjangoValidationError as e:
            raise serializers.ValidationError(
                e.message_dict if hasattr(e, "message_dict") else e.messages
            )
        return booking


class BlockedSlotSerializer(serializers.ModelSerializer):
    court_name = serializers.CharField(source="court.name", read_only=True)

    class Meta:
        model = BlockedSlot
        fields = ("id", "court", "court_name", "start_at", "end_at", "reason", "created_at")
        read_only_fields = ("id", "court_name", "created_at")

    def validate(self, attrs):
        start = attrs.get("start_at") or getattr(self.instance, "start_at", None)
        end = attrs.get("end_at") or getattr(self.instance, "end_at", None)
        if start and end and end <= start:
            raise serializers.ValidationError({"end_at": "End time must be after the start time."})
        return attrs


class BookingStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Status.choices)
