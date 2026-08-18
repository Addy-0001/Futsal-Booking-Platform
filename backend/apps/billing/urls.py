from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    CommissionEntryViewSet,
    CommissionSummaryView,
    PayablesView,
    PreviewCommissionView,
    SettlementViewSet,
    VenueStatementView,
)

platform = DefaultRouter()
platform.register("commission", CommissionEntryViewSet, basename="commission")
platform.register("settlements", SettlementViewSet, basename="settlement")

urlpatterns = [
    path("platform/", include(platform.urls)),
    path("platform/payables/", PayablesView.as_view(), name="payables"),
    path("platform/commission-summary/", CommissionSummaryView.as_view(), name="commission-summary"),
    path(
        "platform/venues/<int:venue_id>/commission-preview/",
        PreviewCommissionView.as_view(),
        name="commission-preview",
    ),
    path(
        "admin/venues/<int:venue_id>/statement/",
        VenueStatementView.as_view(),
        name="venue-statement",
    ),
]
