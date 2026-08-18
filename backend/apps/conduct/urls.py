from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import ConductCheckView, PlatformConductViewSet, VenueConductViewSet

venue = DefaultRouter()
venue.register("conduct", VenueConductViewSet, basename="venue-conduct")

platform = DefaultRouter()
platform.register("conduct", PlatformConductViewSet, basename="platform-conduct")

urlpatterns = [
    path("admin/venues/<int:venue_id>/", include(venue.urls)),
    path(
        "admin/venues/<int:venue_id>/conduct-check/",
        ConductCheckView.as_view(),
        name="conduct-check",
    ),
    path("platform/", include(platform.urls)),
]
