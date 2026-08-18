from django.urls import path

from .views import PlatformAnalyticsView, VenueAnalyticsView

urlpatterns = [
    path(
        "admin/venues/<int:venue_id>/analytics/",
        VenueAnalyticsView.as_view(),
        name="venue-analytics",
    ),
    path("platform/analytics/", PlatformAnalyticsView.as_view(), name="platform-analytics"),
]
