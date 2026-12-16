from django.db import models
from django.conf import settings

KINDS = (
    "chapter",
    "verse",
    "reciter",
    "audio",
    "dua",
    "azkar",
    "name",
    "daily",
    "policy",
)


class CurrentRevisions(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(kind__in=KINDS)


class CurrentSources(models.Manager):
    def get_queryset(self):
        # Keep retired editions available to historical foreign keys only.
        return super().get_queryset().exclude(
            provider="hadithapi"
        ).exclude(edition__in=("ara-nawawi", "ara-qudsi"))


class Source(models.Model):
    objects = CurrentSources()

    edition = models.SlugField(unique=True)
    provider = models.CharField(
        max_length=16,
        choices=[(x, x) for x in ("curated", "alquran")],
        default="curated",
    )
    resource = models.CharField(max_length=80, blank=True)
    title = models.CharField(max_length=200)
    attribution = models.CharField(max_length=500)
    license_url = models.URLField()
    language = models.CharField(max_length=16)
    rights_evidence = models.CharField(max_length=500)
    storage_permitted = models.BooleanField(default=False)
    audio_permitted = models.BooleanField(default=False)
    approved = models.BooleanField(default=False)
    proposer = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL
    )

    def public(self):
        return {
            "id": self.pk,
            "edition": self.edition,
            "provider": self.provider,
            "resource": self.resource,
            "title": self.title,
            "attribution": self.attribution,
            "license_url": self.license_url,
            "language": self.language,
            **({"text_source": "Tanzil Project via AlQuran Cloud",
                "text_source_url": "https://tanzil.net/",
                "text_license_url": "https://tanzil.net/docs/Text_License"}
               if self.provider == "alquran" and self.edition == "quran-uthmani" else {}),
        }


class Revision(models.Model):
    objects = CurrentRevisions()

    source = models.ForeignKey(Source, on_delete=models.PROTECT)
    kind = models.CharField(max_length=18, choices=[(x, x) for x in KINDS])
    ref = models.CharField(max_length=120)
    parent = models.CharField(max_length=120, blank=True)
    book = models.CharField(max_length=120, blank=True)
    position = models.PositiveIntegerField(default=1)
    text = models.TextField()
    arabic = models.TextField(blank=True)
    audio_url = models.URLField(blank=True)
    repetitions = models.PositiveSmallIntegerField(null=True, blank=True)
    grade_attribution = models.CharField(max_length=200, blank=True)
    grade = models.CharField(max_length=160, blank=True)
    review_evidence = models.CharField(max_length=500, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    state = models.CharField(max_length=16, default="draft")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["source", "kind", "ref"],
                condition=models.Q(state="published"),
                name="one_published_revision",
            )
        ]
        indexes = [models.Index(fields=["state", "kind", "parent", "position"])]

    def public(self):
        return {
            "id": self.pk,
            "corpus": self.kind,
            "canonical_ref": self.ref,
            "parent": self.parent,
            "position": self.position,
            "text": self.text,
            "arabic": self.arabic,
            "audio_url": self.audio_url,
            "grade": self.grade,
            "grade_attribution": self.grade_attribution,
            "repetitions": self.repetitions,
            "book": self.book,
            "source": self.source.public(),
        }


def published():
    return (
        Revision.objects.select_related("source")
        .filter(state="published", source__approved=True)
        .order_by("position", "pk")
    )
