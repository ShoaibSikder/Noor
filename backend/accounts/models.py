import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower


class Member(AbstractUser):
    purge_after = models.DateTimeField(null=True, blank=True)
    email = models.EmailField(unique=True)
    verified = models.BooleanField(default=False)
    google_sub = models.CharField(max_length=255, unique=True, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("email"), name="unique_member_email_lower")
        ]


class Proof(models.Model):
    member = models.ForeignKey(Member, null=True, on_delete=models.CASCADE)
    digest = models.CharField(max_length=64, unique=True)
    purpose = models.CharField(max_length=20)
    binding = models.CharField(max_length=64, blank=True)
    expires = models.DateTimeField(db_index=True)


class Device(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    member = models.ForeignKey(Member, on_delete=models.CASCADE)
    expires = models.DateTimeField()
    key = models.CharField(max_length=64, unique=True)
    created = models.DateTimeField(auto_now_add=True)
