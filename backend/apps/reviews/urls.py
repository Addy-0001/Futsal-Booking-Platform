from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    MyReviewViewSet,
    PlatformReviewViewSet,
    VenueModerationViewSet,
    VenueReviewsView,
)

public = DefaultRouter()
public.register("reviews", VenueReviewsView, basename="venue-reviews")
public.register("my-reviews", MyReviewViewSet, basename="my-review")

venue = DefaultRouter()
venue.register("reviews", VenueModerationViewSet, basename="venue-review")

platform = DefaultRouter()
platform.register("reviews", PlatformReviewViewSet, basename="platform-review")

urlpatterns = [
    path("", include(public.urls)),
    path("admin/venues/<int:venue_id>/", include(venue.urls)),
    path("platform/", include(platform.urls)),
]
