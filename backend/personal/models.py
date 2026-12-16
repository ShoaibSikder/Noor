import uuid
from django.db import models
from django.conf import settings


class Owned(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    class Meta:
        abstract = True


class Preference(models.Model):
    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, primary_key=True
    )
    values = models.JSONField(default=dict)


class Bookmark(Owned):
    corpus = models.CharField(max_length=18)
    canonical_ref = models.CharField(max_length=120)
    edition_key = models.SlugField()
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "corpus", "canonical_ref", "edition_key"],
                name="unique_bookmark",
            )
        ]


class Progress(Owned):
    edition_key = models.SlugField()
    chapter = models.PositiveSmallIntegerField()
    verse = models.PositiveSmallIntegerField()
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "edition_key"], name="unique_position"
            )
        ]


class Goal(Owned):
    unit = models.CharField(
        max_length=12, choices=[(x, x) for x in ("verses", "chapters", "pages")]
    )
    period = models.CharField(
        max_length=12, choices=[(x, x) for x in ("day", "week", "month")]
    )
    target = models.PositiveIntegerField()
    start_date = models.DateField()
    is_active = models.BooleanField(default=True)


class Export(Owned):
    expires = models.DateTimeField()
