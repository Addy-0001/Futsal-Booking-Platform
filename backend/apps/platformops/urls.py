from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AuditEventViewSet,
    ImpersonateView,
    PlatformMembershipViewSet,
    PlatformUserViewSet,
    PlatformVenueViewSet,
    TicketViewSet,
)

platform = DefaultRouter()
platform.register("users", PlatformUserViewSet, basename="platform-user")
platform.register("memberships", PlatformMembershipViewSet, basename="platform-membership")
platform.register("venues-manage", PlatformVenueViewSet, basename="platform-venue-manage")
platform.register("audit", AuditEventViewSet, basename="platform-audit")

tickets = DefaultRouter()
tickets.register("tickets", TicketViewSet, basename="ticket")

urlpatterns = [
    path("platform/", include(platform.urls)),
    path("platform/impersonate/", ImpersonateView.as_view(), name="impersonate"),
    path("", include(tickets.urls)),
]
