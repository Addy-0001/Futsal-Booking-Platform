from django.utils.crypto import get_random_string
from rest_framework import serializers

from apps.accounts.models import Membership, User, VenueRole
from apps.venues.models import Venue

from .models import AuditEvent, Ticket, TicketMessage


def person(user):
    if not user:
        return None
    return {"id": user.pk, "name": user.full_name or user.phone, "phone": user.phone}


class AuditEventSerializer(serializers.ModelSerializer):
    actor = serializers.SerializerMethodField()
    on_behalf_of = serializers.SerializerMethodField()
    venue_name = serializers.CharField(source="venue.name", read_only=True, default="")
    changes = serializers.SerializerMethodField()

    class Meta:
        model = AuditEvent
        fields = (
            "id",
            "actor",
            "on_behalf_of",
            "action",
            "target_type",
            "target_id",
            "target_label",
            "venue",
            "venue_name",
            "summary",
            "changes",
            "ip",
            "created_at",
        )

    def get_actor(self, obj):
        return person(obj.actor)

    def get_on_behalf_of(self, obj):
        return person(obj.on_behalf_of)

    def get_changes(self, obj):
        keys = set(obj.before) | set(obj.after)
        return [
            {"field": k, "from": obj.before.get(k), "to": obj.after.get(k)}
            for k in sorted(keys)
        ]


class TicketMessageSerializer(serializers.ModelSerializer):
    author = serializers.SerializerMethodField()

    class Meta:
        model = TicketMessage
        fields = ("id", "author", "body", "is_internal", "created_at")
        read_only_fields = ("id", "author", "created_at")

    def get_author(self, obj):
        return person(obj.author)


class TicketSerializer(serializers.ModelSerializer):
    opened_by = serializers.SerializerMethodField()
    assigned_to_name = serializers.SerializerMethodField()
    venue_name = serializers.CharField(source="venue.name", read_only=True, default="")
    message_count = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = (
            "id",
            "subject",
            "category",
            "status",
            "priority",
            "opened_by",
            "venue",
            "venue_name",
            "booking",
            "assigned_to",
            "assigned_to_name",
            "message_count",
            "created_at",
            "updated_at",
            "resolved_at",
        )
        read_only_fields = ("id", "opened_by", "created_at", "updated_at", "resolved_at")

    def get_opened_by(self, obj):
        return person(obj.opened_by)

    def get_assigned_to_name(self, obj):
        u = obj.assigned_to
        return (u.full_name or u.phone) if u else ""

    def get_message_count(self, obj):
        return obj.messages.count()


class TicketDetailSerializer(TicketSerializer):
    messages = serializers.SerializerMethodField()

    class Meta(TicketSerializer.Meta):
        fields = TicketSerializer.Meta.fields + ("messages",)

    def get_messages(self, obj):
        qs = obj.messages.select_related("author")
        # Internal notes never leave the platform panel.
        if not self.context.get("include_internal"):
            qs = qs.filter(is_internal=False)
        return TicketMessageSerializer(qs, many=True).data


class PlatformUserSerializer(serializers.ModelSerializer):
    """Full user record for the platform panel, including role and memberships."""

    memberships = serializers.SerializerMethodField()
    booking_count = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = User
        fields = (
            "id",
            "phone",
            "email",
            "full_name",
            "platform_role",
            "phone_verified",
            "is_active",
            "is_staff",
            "date_joined",
            "memberships",
            "booking_count",
        )
        read_only_fields = ("id", "date_joined", "memberships", "booking_count")

    def get_memberships(self, obj):
        return [
            {
                "id": m.pk,
                "venue": m.venue_id,
                "venue_name": m.venue.name,
                "role": m.role,
                "is_active": m.is_active,
            }
            for m in obj.memberships.select_related("venue")
        ]


class PlatformUserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = User
        fields = ("phone", "full_name", "email", "platform_role", "password", "is_active")

    def create(self, validated):
        # No password given means the account exists but cannot be signed into
        # until an operator sets one. Better than a guessable default.
        password = validated.pop("password", "") or get_random_string(32)
        return User.objects.create_user(validated.pop("phone"), password, **validated)


class MembershipWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Membership
        fields = ("id", "user", "venue", "role", "extra_permissions", "is_active")

    def validate_role(self, value):
        if value not in VenueRole.values:
            raise serializers.ValidationError("Unknown role.")
        return value


class PlatformVenueWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Venue
        fields = (
            "id",
            "name",
            "slug",
            "city",
            "address",
            "description",
            "phone",
            "is_active",
            "advance_type",
            "advance_value",
            "commission_percent",
            "notifications_enabled",
            "reminder_hours",
            "notify_staff_on_booking",
        )
        extra_kwargs = {"slug": {"required": False}}


class ImpersonateSerializer(serializers.Serializer):
    """Impersonate a specific user, or whoever owns a given venue."""

    user = serializers.IntegerField(required=False)
    venue = serializers.IntegerField(required=False)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=200)

    def validate(self, attrs):
        if not attrs.get("user") and not attrs.get("venue"):
            raise serializers.ValidationError("Give a user or a venue to act as.")
        return attrs
