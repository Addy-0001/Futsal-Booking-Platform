from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import MyRegularViewSet, PlatformRegularViewSet, VenueRegularViewSet

public = DefaultRouter()
public.register("regulars", MyRegularViewSet, basename="my-regular")

venue = DefaultRouter()
venue.register("regulars", VenueRegularViewSet, basename="venue-regular")

platform = DefaultRouter()
platform.register("regulars", PlatformRegularViewSet, basename="platform-regular")

urlpatterns = [
    path("", include(public.urls)),
    path("admin/venues/<int:venue_id>/", include(venue.urls)),
    path("platform/", include(platform.urls)),
]
