from django.conf import settings
from django.db import models
from library.models import Revision


class Report(models.Model):
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL
    )
    revision = models.ForeignKey(Revision, on_delete=models.PROTECT)
    message = models.CharField(max_length=2000)
    status = models.CharField(max_length=20, default="open")


class Event(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL
    )
    request_id = models.CharField(max_length=36, blank=True)
    action = models.CharField(max_length=50)
    target = models.CharField(max_length=100)
    created = models.DateTimeField(auto_now_add=True)
