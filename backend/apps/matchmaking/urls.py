from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import FreeAgentViewSet, ListingViewSet, ModerationViewSet

public = DefaultRouter()
public.register("games", ListingViewSet, basename="game")
public.register("free-agents", FreeAgentViewSet, basename="free-agent")

platform = DefaultRouter()
platform.register("games", ModerationViewSet, basename="platform-game")

urlpatterns = [
    path("", include(public.urls)),
    path("platform/", include(platform.urls)),
]
