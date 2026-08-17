from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.bookings.views import MyBookingViewSet, VenueBlockViewSet, VenueBookingViewSet

from .views import PlatformVenueView, SportListView, VenueCourtViewSet, VenueViewSet

public = DefaultRouter()
public.register("venues", VenueViewSet, basename="venue")
public.register("bookings", MyBookingViewSet, basename="my-booking")

venue_scoped = DefaultRouter()
venue_scoped.register("courts", VenueCourtViewSet, basename="venue-court")
venue_scoped.register("bookings", VenueBookingViewSet, basename="venue-booking")
venue_scoped.register("blocks", VenueBlockViewSet, basename="venue-block")

urlpatterns = [
    path("sports/", SportListView.as_view(), name="sport-list"),
    path("platform/venues/", PlatformVenueView.as_view(), name="platform-venues"),
    path("", include(public.urls)),
    path("admin/venues/<int:venue_id>/", include(venue_scoped.urls)),
]
