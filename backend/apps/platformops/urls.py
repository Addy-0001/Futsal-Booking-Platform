from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .catalogue import (
    PlatformBlockViewSet,
    PlatformBookingViewSet,
    PlatformCourtViewSet,
    PlatformHolidayViewSet,
    PlatformHoursViewSet,
    PlatformPaymentViewSet,
    PlatformPriceRuleViewSet,
    PlatformSportViewSet,
)
from .search import BulkUserActionView, SearchView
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
platform.register("sports", PlatformSportViewSet, basename="platform-sport")
platform.register("courts", PlatformCourtViewSet, basename="platform-court")
platform.register("hours", PlatformHoursViewSet, basename="platform-hours")
platform.register("bookings", PlatformBookingViewSet, basename="platform-booking")
platform.register("blocks", PlatformBlockViewSet, basename="platform-block")
platform.register("price-rules", PlatformPriceRuleViewSet, basename="platform-price-rule")
platform.register("holidays", PlatformHolidayViewSet, basename="platform-holiday")
platform.register("payments", PlatformPaymentViewSet, basename="platform-payment")

tickets = DefaultRouter()
tickets.register("tickets", TicketViewSet, basename="ticket")

urlpatterns = [
    path("platform/", include(platform.urls)),
    path("platform/impersonate/", ImpersonateView.as_view(), name="impersonate"),
    path("platform/search/", SearchView.as_view(), name="platform-search"),
    path("platform/users-bulk/", BulkUserActionView.as_view(), name="platform-users-bulk"),
    path("", include(tickets.urls)),
]
