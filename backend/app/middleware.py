"""
Custom Role-Based Access Control (RBAC) middleware.

Rules (from the project spec):
  * Unauthenticated users are redirected to the login page (HTTP 302).
    JSON/API paths get a 401 JSON response instead of a redirect.
  * Authenticated users hitting a URL their role may not use get HTTP 403.

Which prefix belongs to which role lives in settings.RBAC_RULES.
"""
from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse


class RoleBasedAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path

        if path.startswith(tuple(settings.RBAC_PUBLIC_PREFIXES)):
            return self.get_response(request)

        is_api = path.startswith("/api/")

        if not request.user.is_authenticated:
            if is_api:
                return JsonResponse({"error": "Authentication required."}, status=401)
            return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)

        for prefix, allowed_roles in settings.RBAC_RULES.items():
            if path.startswith(prefix) and request.user.role not in allowed_roles:
                if is_api:
                    return JsonResponse({"error": "Forbidden."}, status=403)
                raise PermissionDenied  # rendered by handler403 -> templates/errors/403.html

        return self.get_response(request)


def is_path_allowed(user, path):
    """True if this user's role may open this URL path (same rules the middleware enforces)."""
    for prefix, allowed_roles in settings.RBAC_RULES.items():
        if path.startswith(prefix) and user.role not in allowed_roles:
            return False
    return True
