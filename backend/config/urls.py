from django.conf import settings
from django.urls import include, path

from django.conf.urls.static import static

# Django admin is deliberately not routed. The superadmin panel is the only
# administrative surface on this project, so anything manageable must be
# reachable through the API below. See claude-cowork/cowork.md.
urlpatterns = [
    path("api/auth/", include("apps.accounts.urls")),
    path("api/", include("apps.venues.urls")),
    path("api/", include("apps.platformops.urls")),
    path("api/", include("apps.billing.urls")),
    path("api/", include("apps.notifications.urls")),
    path("api/", include("apps.tournaments.urls")),
    path("api/", include("apps.matchmaking.urls")),
    path("api/", include("apps.regulars.urls")),
    path("api/", include("apps.addons.urls")),
    path("api/", include("apps.waitlist.urls")),
    path("api/", include("apps.reviews.urls")),
    path("api/", include("apps.analytics.urls")),
    path("api/", include("apps.conduct.urls")),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
