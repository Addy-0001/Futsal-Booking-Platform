from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.accounts.permissions import IsPlatformAdmin
from apps.accounts.validators import normalize_phone
from apps.platformops.views import AuditedModelViewSet

from .models import Notification, Status, Template
from .services import PLACEHOLDERS, request_otp, verify_otp


class TemplateSerializer(serializers.ModelSerializer):
    event_label = serializers.CharField(source="get_event_display", read_only=True)
    placeholders = serializers.SerializerMethodField()
    updated_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Template
        fields = (
            "id",
            "event",
            "event_label",
            "channel",
            "body",
            "is_active",
            "placeholders",
            "updated_by_name",
            "updated_at",
        )
        read_only_fields = ("id", "event_label", "placeholders", "updated_by_name", "updated_at")

    def get_placeholders(self, obj):
        return PLACEHOLDERS.get(obj.event, [])

    def get_updated_by_name(self, obj):
        u = obj.updated_by
        return (u.full_name or u.phone) if u else ""


class NotificationSerializer(serializers.ModelSerializer):
    event_label = serializers.CharField(source="get_event_display", read_only=True)
    venue_name = serializers.CharField(source="venue.name", read_only=True, default="")

    class Meta:
        model = Notification
        fields = (
            "id",
            "event",
            "event_label",
            "channel",
            "to_phone",
            "body",
            "status",
            "scheduled_for",
            "sent_at",
            "attempts",
            "error",
            "booking",
            "venue",
            "venue_name",
            "created_at",
        )
        read_only_fields = fields


class TemplateViewSet(AuditedModelViewSet):
    """Message wording, editable without a deploy."""

    audit_name = "template"
    serializer_class = TemplateSerializer
    queryset = Template.objects.all()
    http_method_names = ["get", "put", "patch", "head", "options"]

    def audit_venue(self, instance):
        return None

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)
        super().perform_update(serializer)


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    """The delivery log. Read-only apart from resending a failure."""

    permission_classes = [IsPlatformAdmin]
    serializer_class = NotificationSerializer

    def get_queryset(self):
        qs = Notification.objects.select_related("venue")
        params = self.request.query_params
        if state := params.get("status"):
            qs = qs.filter(status=state)
        if event := params.get("event"):
            qs = qs.filter(event=event)
        if venue := params.get("venue"):
            qs = qs.filter(venue_id=venue)
        if phone := params.get("phone"):
            qs = qs.filter(to_phone__icontains=phone)
        return qs

    @action(detail=True, methods=["post"])
    def resend(self, request, pk=None):
        """Put a failed message back in the queue.

        Resets attempts, because an operator retrying by hand has usually fixed
        whatever caused the failure.
        """
        notification = self.get_object()
        if notification.status == Status.SENT:
            return Response(
                {"detail": "That message was already sent."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        notification.status = Status.PENDING
        notification.attempts = 0
        notification.error = ""
        notification.scheduled_for = None
        notification.save(update_fields=["status", "attempts", "error", "scheduled_for"])

        from .tasks import send_notification

        send_notification.delay(notification.pk)
        notification.refresh_from_db()
        return Response(NotificationSerializer(notification).data)


class OtpThrottle(AnonRateThrottle):
    scope = "otp"


class PhoneSerializer(serializers.Serializer):
    phone = serializers.CharField()

    def validate_phone(self, value):
        from django.core.exceptions import ValidationError as DjangoValidationError

        try:
            return normalize_phone(value)
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.messages)


class VerifySerializer(PhoneSerializer):
    code = serializers.CharField(max_length=6)


class RequestOtpView(APIView):
    """Send a verification code.

    Public, because signup needs it before an account exists. Throttled hard:
    every send costs money and an unthrottled endpoint is a way to bill us.
    """

    permission_classes = [AllowAny]
    throttle_classes = [OtpThrottle]

    def post(self, request):
        s = PhoneSerializer(data=request.data)
        s.is_valid(raise_exception=True)

        _, error = request_otp(s.validated_data["phone"])
        if error:
            return Response({"detail": error}, status=status.HTTP_429_TOO_MANY_REQUESTS)
        return Response({"detail": "Code sent."})


class VerifyOtpView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [OtpThrottle]

    def post(self, request):
        s = VerifySerializer(data=request.data)
        s.is_valid(raise_exception=True)

        ok, error = verify_otp(s.validated_data["phone"], s.validated_data["code"])
        if not ok:
            return Response({"code": [error]}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": "Number verified.", "phone_verified": True})
