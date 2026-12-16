import time
import uuid
from django.contrib.auth import logout
from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework.views import APIView
from rest_framework.exceptions import PermissionDenied, ValidationError, APIException
from rest_framework.pagination import PageNumberPagination


class Lifetime:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.request_id = str(uuid.uuid4())
        old_key = request.session.session_key
        devices = None
        if request.user.is_authenticated:
            from accounts.models import Device
            from accounts.views import session_digest
            from datetime import timedelta
            from django.utils import timezone

            now = timezone.now()
            devices = Device.objects.filter(
                member=request.user,
                key=session_digest(request.session.session_key),
                expires__gt=now,
            )
            if time.time() - request.session.get(
                "started", 0
            ) > 604800 or not devices.update(expires=now + timedelta(days=1)):
                logout(request)
        response = self.get_response(request)
        # Django rotates the session key when an administrator changes their password.
        if devices is not None and request.user.is_authenticated and old_key != request.session.session_key:
            devices.filter(member=request.user).update(key=session_digest(request.session.session_key))
        response["X-Request-ID"] = request.request_id
        response["Cache-Control"] = "private, no-store"
        response["X-Frame-Options"] = "DENY"
        return response


def csrf_failure(request, reason=""):
    return JsonResponse(
        {
            "success": False,
            "error": {
                "code": "CSRF",
                "message": "CSRF validation failed",
                "details": {},
                "request_id": getattr(request, "request_id", ""),
            },
        },
        status=403,
    )


@method_decorator(csrf_protect, name="dispatch")
class Endpoint(APIView):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.method in ("POST", "PATCH", "PUT") and not isinstance(
            request.data, dict
        ):
            raise ValidationError("Expected a JSON object")


class Conflict(APIException):
    status_code = 409
    default_detail = "Conflicting state"


class Unavailable(APIException):
    status_code = 503
    default_detail = "Resource temporarily unavailable"


def recent(request):
    if time.time() - request.session.get("recent", 0) > 600:
        raise PermissionDenied("Sign in again")


def string(data, key, limit=200):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > limit or "\x00" in value:
        raise ValidationError({key: "Invalid or missing value"})
    return value.strip()


class Pages(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


def page(request, rows, serialize):
    pages = Pages()
    batch = pages.paginate_queryset(rows, request)
    return pages.get_paginated_response([serialize(row) for row in batch])
