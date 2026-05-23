from django.http import HttpResponseForbidden
from django.urls import resolve

ROLE_PATHS = {
    "admin": ["/gov", "/admin"],
    "manager": ["/manager"],
    "business": ["/business"],
    "citizen": ["/citizen"],
}

ROLE_ALIASES = {
    "super admin": "admin",
    "dowladda hoose officer": "manager",
    "municipal officer": "manager",
    "officer": "manager",
    "manager": "manager",
    "ganacsade": "business",
    "business owner": "business",
    "citizen": "citizen",
}


class RoleAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        # Allow public and auth paths
        if path == "/" or path.startswith(("/about", "/dashboard", "/login", "/post-login", "/logout", "/static/", "/verify", "/business/register", "/business/directory", "/complaints/new", "/media/")):
            return self.get_response(request)
        user = request.user
        if not user.is_authenticated:
            return self.get_response(request)
        role_name = getattr(getattr(user, "role", None), "role_name", "") or ("admin" if user.is_superuser else "")
        role_key = ROLE_ALIASES.get(role_name.lower(), role_name.lower())
        if role_key in ("admin", "business", "citizen"):
            allowed_prefixes = ROLE_PATHS["admin"] + ROLE_PATHS["business"] + ROLE_PATHS["citizen"] if user.is_superuser else ROLE_PATHS[role_key]
            if not any(path.startswith(prefix) for prefix in allowed_prefixes):
                return HttpResponseForbidden("Unauthorized")
        return self.get_response(request)
