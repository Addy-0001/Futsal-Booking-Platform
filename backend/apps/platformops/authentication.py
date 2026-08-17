from rest_framework_simplejwt.authentication import JWTAuthentication

from apps.accounts.models import User


class ImpersonationAwareJWTAuthentication(JWTAuthentication):
    """Standard JWT auth, plus awareness of impersonation.

    When a token carries `imp_by`, the request authenticates as the target user
    (so every permission check behaves exactly as it would for them) while
    `request.impersonated_by` records who is really at the keyboard. The audit
    log reads that, so an operator's actions are never filed under the venue
    owner's name.
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None

        user, token = result
        request.impersonated_by = None

        admin_id = token.get("imp_by")
        if admin_id:
            request.impersonated_by = User.objects.filter(
                pk=admin_id, is_active=True
            ).first()
            # A token minted by someone who has since lost platform access is
            # no longer trustworthy.
            if request.impersonated_by is None or not request.impersonated_by.is_platform_admin:
                return None

        return user, token
