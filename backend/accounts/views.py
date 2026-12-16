import time
from datetime import timedelta

from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework.response import Response
from config.api import Endpoint
from .models import Device


class StaffCsrf(Endpoint):
    action = "csrf"

    def get(self, request):
        return Response({"csrfToken": get_token(request)})


def session_digest(key):
    return salted_hmac("noor.device", key or "", algorithm="sha256").hexdigest()


def track_login(request, user, old):
    request.session.cycle_key()
    Device.objects.filter(key=session_digest(old)).delete()
    now = time.time()
    request.session.update({"started": now, "recent": now})
    Device.objects.create(
        member=user,
        key=session_digest(request.session.session_key),
        expires=timezone.now() + timedelta(days=1),
    )


def revoke(user):
    Device.objects.filter(member=user).delete()


