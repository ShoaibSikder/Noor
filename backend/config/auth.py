from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.throttling import UserRateThrottle
from rest_framework.authentication import SessionAuthentication


class Session(SessionAuthentication):
    def authenticate_header(self, request):
        return "Session"


class StaffRateThrottle(UserRateThrottle):
    def get_cache_key(self, request, view):
        # Anonymous requests already have a separate IP limit.
        if not request.user.is_authenticated:
            return None
        return super().get_cache_key(request, view)


class SessionSchema(OpenApiAuthenticationExtension):
    target_class = "config.auth.Session"
    name = "sessionCookie"

    def get_security_definition(self, auto_schema):
        return {"type": "apiKey", "in": "cookie", "name": "sessionid"}
