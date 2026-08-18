from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    PublicTournamentViewSet,
    VenueMatchViewSet,
    VenueTeamViewSet,
    VenueTournamentViewSet,
)

public = DefaultRouter()
public.register("tournaments", PublicTournamentViewSet, basename="tournament")

venue = DefaultRouter()
venue.register("tournaments", VenueTournamentViewSet, basename="venue-tournament")
venue.register("tournament-teams", VenueTeamViewSet, basename="venue-team")
venue.register("tournament-matches", VenueMatchViewSet, basename="venue-match")

urlpatterns = [
    path("", include(public.urls)),
    path("admin/venues/<int:venue_id>/", include(venue.urls)),
]
