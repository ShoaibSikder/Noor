from django.db import transaction
from django.shortcuts import get_object_or_404
from django_otp import login as otp_login
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from config.api import Endpoint, Conflict, recent, page, string
from accounts.models import Member
from accounts.views import revoke
from django.contrib.auth.models import Group
from library.models import Source, Revision
from .models import Report, Event


class SourceInput(serializers.ModelSerializer):
    class Meta:
        model = Source
        fields = [
            "edition",
            "provider",
            "resource",
            "title",
            "language",
            "attribution",
            "license_url",
            "rights_evidence",
            "storage_permitted",
            "audio_permitted",
        ]

    def validate(self, values):
        provider = values.get("provider", getattr(self.instance, "provider", "curated"))
        if provider != "curated" and not values.get(
            "resource", getattr(self.instance, "resource", "")
        ):
            raise serializers.ValidationError("Provider resource identifier required")
        return values

    def validate_license_url(self, value):
        if not value.startswith("https://"):
            raise serializers.ValidationError("HTTPS required")
        return value


class RevisionInput(serializers.ModelSerializer):
    text = serializers.CharField(trim_whitespace=False, max_length=32000)
    arabic = serializers.CharField(
        trim_whitespace=False, max_length=32000, required=False, allow_blank=True
    )

    class Meta:
        model = Revision
        fields = [
            "source",
            "kind",
            "ref",
            "position",
            "parent",
            "book",
            "text",
            "arabic",
            "audio_url",
            "grade",
            "grade_attribution",
            "repetitions",
        ]

    def validate(self, values):
        if values.get("grade") and not values.get("grade_attribution"):
            raise serializers.ValidationError("Grading attribution required")
        if values.get("repetitions") == 0:
            raise serializers.ValidationError("Positive repetition count required")
        if values["kind"] == "chapter":
            if not 1 <= values.get("position", 1) <= 114 or values["ref"] != str(
                values.get("position", 1)
            ):
                raise serializers.ValidationError("Invalid canonical chapter")
        if values["kind"] in ("verse", "audio"):
            import re

            match = re.fullmatch(r"([1-9][0-9]{0,2}):([1-9][0-9]{0,2})", values["ref"])
            if (
                not match
                or int(match[1]) > 114
                or int(match[2]) > 286
                or values.get("parent") != match[1]
                or values.get("position", 1) != int(match[2])
            ):
                raise serializers.ValidationError("Invalid canonical verse reference")
        return values

    def validate_audio_url(self, value):
        if value and not value.startswith("https://"):
            raise serializers.ValidationError("HTTPS required")
        return value


def permit(r, *roles):
    if not r.user.is_verified() or not (
        r.user.is_superuser or r.user.groups.filter(name__in=roles).exists()
    ):
        raise PermissionDenied()


def event(r, action, obj):
    Event.objects.create(
        actor=r.user,
        action=action,
        target=f"{obj._meta.label_lower}/{obj.pk}",
        request_id=r.request_id,
    )


class Staff(Endpoint):
    action = ""

    def check_permissions(self, request):
        super().check_permissions(request)
        if not request.user.is_staff:
            raise PermissionDenied()

    def get(self, r, pk=None):
        a = self.action
        if a in ("overview", "audit", "users"):
            permit(r, "admin")
        elif a in ("reviews", "reports"):
            permit(r, "reviewer")
        else:
            permit(r, "editor", "reviewer", "publisher")
        if a == "overview":
            return Response(
                {
                    "members": Member.objects.count(),
                    "open_reports": Report.objects.filter(status="open").count(),
                    "pending": Revision.objects.filter(state="submitted").count(),
                }
            )
        if a == "audit":
            return page(r, Event.objects.order_by("-pk").values(), lambda x: x)
        if a == "users":
            u = get_object_or_404(Member, pk=pk)
            return Response(
                {
                    "id": u.pk,
                    "active": u.is_active,
                    "roles": list(u.groups.values_list("name", flat=True)),
                }
            )
        if a == "sources":
            return page(
                r,
                Source.objects.order_by("pk"),
                lambda x: {
                    **SourceInput(x).data,
                    "id": x.pk,
                    "proposer": x.proposer_id,
                    "approved": x.approved,
                },
            )
        if a == "reports":
            rows = Report.objects.order_by("pk").values(
                "id", "revision_id", "status", "message"
            )
            return (
                Response(get_object_or_404(rows, pk=pk))
                if pk
                else page(r, rows, lambda x: x)
            )
        rows = Revision.objects.select_related("source").order_by("pk")
        if a == "reviews":
            rows = rows.filter(state="submitted")
        return page(
            r,
            rows,
            lambda x: {
                **x.public(),
                "state": x.state,
                "author": x.author_id,
                "reviewer": x.reviewer_id,
                "evidence": x.review_evidence,
            },
        )

    @transaction.atomic
    def post(self, r, pk=None):
        a = self.action
        if a == "mfa":
            recent(r)
            device = get_object_or_404(
                TOTPDevice.objects.select_for_update(),
                user=r.user,
                confirmed=True,
                name="staff",
            )
            if not device.verify_token(string(r.data, "code", 8)):
                # Commit the device throttle even when verification fails.
                return Response({"detail": "Invalid code"}, status=403)
            otp_login(r, device)
            return Response(status=204)
        if a in ("sources", "revisions"):
            permit(r, "editor")
            form = (SourceInput if a == "sources" else RevisionInput)(data=r.data)
            form.is_valid(raise_exception=True)
            obj = form.save(
                **({"proposer": r.user} if a == "sources" else {"author": r.user})
            )
        else:
            permit(
                r,
                {
                    "submit": "editor",
                    "decision": "reviewer",
                    "publish": "publisher",
                    "withdraw": "publisher",
                }[a],
            )
            source_id = get_object_or_404(Revision, pk=pk).source_id
            source = Source.objects.select_for_update().get(pk=source_id)
            item = Revision.objects.select_for_update().get(pk=pk)
            if a == "submit" and item.state == "draft" and item.author_id == r.user.pk:
                item.state = "submitted"
            elif (
                a == "decision"
                and item.state == "submitted"
                and item.author_id != r.user.pk
            ):
                decision = string(r.data, "decision")
                if decision not in ("approve", "reject"):
                    raise ValidationError("Expected approve or reject")
                item.state = "approved" if decision == "approve" else "rejected"
                item.review_evidence = string(r.data, "evidence", 500)
                item.reviewer = r.user
            elif (
                a == "publish"
                and item.state == "approved"
                and source.approved
                and source.storage_permitted
                and (not item.audio_url or source.audio_permitted)
                and item.reviewer_id
                and item.reviewer_id != item.author_id
            ):
                Revision.objects.filter(
                    kind=item.kind, ref=item.ref, source=source, state="published"
                ).update(state="superseded")
                item.state = "published"
            elif a == "withdraw" and item.state == "published":
                item.state = "withdrawn"
            else:
                raise Conflict("Transition unavailable")
            item.save()
            obj = item
        event(r, a, obj)
        return Response(
            {"id": obj.pk}, status=201 if a in ("sources", "revisions") else 200
        )

    @transaction.atomic
    def patch(self, r, pk):
        if self.action == "sources":
            obj = get_object_or_404(Source.objects.select_for_update(), pk=pk)
            if "approved" in r.data:
                permit(r, "reviewer")
                if (
                    obj.proposer_id == r.user.pk
                    or type(r.data["approved"]) is not bool
                    or set(r.data) != {"approved"}
                ):
                    raise PermissionDenied()
                if r.data["approved"] and not (
                    obj.storage_permitted and obj.rights_evidence
                ):
                    raise Conflict("Document storage rights first")
                obj.approved = r.data["approved"]
                obj.save()
            else:
                permit(r, "editor")
                if obj.approved or obj.revision_set.exists():
                    raise Conflict(
                        "Create a new source for changed rights or attribution"
                    )
                form = SourceInput(obj, data=r.data, partial=True)
                form.is_valid(raise_exception=True)
                form.save(proposer=r.user)
        elif self.action == "reports":
            permit(r, "reviewer")
            obj = get_object_or_404(Report.objects.select_for_update(), pk=pk)
            status = string(r.data, "status")
            if status not in ("open", "reviewing", "resolved", "dismissed"):
                raise ValidationError("Invalid status")
            obj.status = status
            obj.save()
        else:
            permit(r, "admin")
            recent(r)
            obj = get_object_or_404(Member.objects.select_for_update(), pk=pk)
            if obj == r.user or obj.is_superuser or obj.purge_after:
                raise PermissionDenied()
            if "role" in r.data:
                role = r.data["role"]
                if role not in ("member", "editor", "reviewer", "publisher", "admin"):
                    raise ValidationError("Unknown role")
                obj.groups.set(
                    []
                    if role == "member"
                    else [Group.objects.get_or_create(name=role)[0]]
                )
            if "active" in r.data:
                if type(r.data["active"]) is not bool:
                    raise ValidationError("Expected boolean")
                obj.is_active = r.data["active"]
                obj.save()
            revoke(obj)
        event(r, "update-" + self.action, obj)
        return Response(status=204)
