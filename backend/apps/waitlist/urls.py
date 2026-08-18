from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import MyWaitlistViewSet, PlatformWaitlistViewSet, VenueWaitlistView

public = DefaultRouter()
public.register("waitlist", MyWaitlistViewSet, basename="my-waitlist")

platform = DefaultRouter()
platform.register("waitlist", PlatformWaitlistViewSet, basename="platform-waitlist")

urlpatterns = [
    path("", include(public.urls)),
    path(
        "admin/venues/<int:venue_id>/waitlist/",
        VenueWaitlistView.as_view(),
        name="venue-waitlist",
    ),
    path("platform/", include(platform.urls)),
]
