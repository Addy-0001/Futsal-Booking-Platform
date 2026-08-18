from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import NotificationViewSet, RequestOtpView, TemplateViewSet, VerifyOtpView

platform = DefaultRouter()
platform.register("templates", TemplateViewSet, basename="template")
platform.register("notifications", NotificationViewSet, basename="notification")

urlpatterns = [
    path("platform/", include(platform.urls)),
    path("auth/otp/request/", RequestOtpView.as_view(), name="otp-request"),
    path("auth/otp/verify/", VerifyOtpView.as_view(), name="otp-verify"),
]
