from rest_framework.permissions import BasePermission


class IsPlatformAdmin(BasePermission):
    """Gate for the superadmin panel."""

    message = "Platform admin access required."

    def has_permission(self, request, view):
        return bool(request.user.is_authenticated and request.user.is_platform_admin)


class HasVenuePermission(BasePermission):
    """Checks a per-venue permission code.

    View declares `required_permission = Perm.SLOT_MANAGE` and resolves the venue
    via `get_venue_id(request)`, defaulting to a `venue_id` url kwarg or query param.
    """

    message = "You do not have permission to do this at this venue."

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        required = getattr(view, "required_permission", None)
        if required is None:
            return True

        if hasattr(view, "get_venue_id"):
            venue_id = view.get_venue_id(request)
        else:
            venue_id = view.kwargs.get("venue_id") or request.query_params.get("venue_id")

        if not venue_id:
            return False

        return required in request.user.permissions_for(venue_id)
