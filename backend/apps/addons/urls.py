from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    CourtAddOnsView,
    MyOrderView,
    OrderQuoteView,
    PlatformAddOnViewSet,
    VenueAddOnViewSet,
    VenueOrderView,
)

venue = DefaultRouter()
venue.register("addons", VenueAddOnViewSet, basename="venue-addon")

platform = DefaultRouter()
platform.register("addons", PlatformAddOnViewSet, basename="platform-addon")

urlpatterns = [
    path("courts/<int:court_id>/addons/", CourtAddOnsView.as_view(), name="court-addons"),
    path("addon-quote/", OrderQuoteView.as_view(), name="addon-quote"),
    path("bookings/<int:booking_id>/addons/", MyOrderView.as_view(), name="my-order"),
    path("admin/venues/<int:venue_id>/", include(venue.urls)),
    path(
        "admin/venues/<int:venue_id>/bookings/<int:booking_id>/addons/",
        VenueOrderView.as_view(),
        name="venue-order",
    ),
    path("platform/", include(platform.urls)),
]
