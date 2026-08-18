from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.bookings.views import MyBookingViewSet, VenueBlockViewSet, VenueBookingViewSet
from apps.pricing.views import (
    HolidayViewSet,
    PaymentViewSet,
    PlatformRevenueView,
    PriceRuleViewSet,
    QuoteView,
    SplitView,
    TakingsView,
)

from .views import PlatformVenueView, SportListView, VenueCourtViewSet, VenueViewSet

public = DefaultRouter()
public.register("venues", VenueViewSet, basename="venue")
public.register("bookings", MyBookingViewSet, basename="my-booking")

venue_scoped = DefaultRouter()
venue_scoped.register("courts", VenueCourtViewSet, basename="venue-court")
venue_scoped.register("bookings", VenueBookingViewSet, basename="venue-booking")
venue_scoped.register("blocks", VenueBlockViewSet, basename="venue-block")
venue_scoped.register("price-rules", PriceRuleViewSet, basename="venue-price-rule")
venue_scoped.register("holidays", HolidayViewSet, basename="venue-holiday")
venue_scoped.register("payments", PaymentViewSet, basename="venue-payment")

urlpatterns = [
    path("sports/", SportListView.as_view(), name="sport-list"),
    path("platform/venues/", PlatformVenueView.as_view(), name="platform-venues"),
    path("platform/revenue/", PlatformRevenueView.as_view(), name="platform-revenue"),
    path("quote/", QuoteView.as_view(), name="quote"),
    path("", include(public.urls)),
    path("admin/venues/<int:venue_id>/", include(venue_scoped.urls)),
    path(
        "admin/venues/<int:venue_id>/takings/", TakingsView.as_view(), name="venue-takings"
    ),
    path(
        "admin/venues/<int:venue_id>/bookings/<int:booking_id>/split/",
        SplitView.as_view(),
        name="venue-split",
    ),
]
