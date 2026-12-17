from django.utils.functional import lazy
from django.utils.translation import get_language
from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.utils.crypto import salted_hmac
from django.conf import settings
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group

from accounts.models import Device, Member
from accounts.views import session_digest, track_login
from editorial.models import Event, Report
from library.models import Revision, Source


def localized(en, bn):
    return bn if get_language() == "bn" else en


class StaffLoginForm(AdminAuthenticationForm):
    """Limit repeated failures for a username and socket peer across workers."""

    def clean(self):
        username = self.cleaned_data.get("username")
        if not username or not self.cleaned_data.get("password"):
            return super().clean()
        peer = self.request.META.get("REMOTE_ADDR", "")
        digest = salted_hmac("noor.admin", f"{peer}:{username.casefold()}", algorithm="sha256")
        key = "admin-login-" + digest.hexdigest()
        failures = cache.get(key, 0)
        if failures >= 8:
            raise ValidationError(localized("Too many attempts. Try again in five minutes.", "অনেকবার চেষ্টা করেছেন। পাঁচ মিনিট পর আবার চেষ্টা করুন।"))
        try:
            result = super().clean()
        except ValidationError:
            cache.set(key, failures + 1, 300)
            raise
        if failures:
            cache.delete(key)
        return result


class NoorAdminSite(admin.AdminSite):
    login_form = StaffLoginForm
    site_header = lazy(localized, str)("Noor administration", "নূর প্রশাসন")
    site_title = lazy(localized, str)("Noor admin", "নূর প্রশাসন")
    site_url = settings.FRONTEND_ORIGIN + "/admin/dashboard"

    def login(self, request, extra_context=None):
        old_key = request.session.session_key
        response = super().login(request, extra_context)
        if request.method == "POST" and response.status_code == 302 and self.has_permission(request):
            track_login(request, request.user, old_key)
        return response

    def logout(self, request, extra_context=None):
        key = session_digest(request.session.session_key)
        response = super().logout(request, extra_context)
        if request.method == "POST" and not request.user.is_authenticated:
            Device.objects.filter(key=key).delete()
        return response


site = NoorAdminSite(name="admin")


class SuperuserManagement:
    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(Member, site=site)
class MemberAdmin(SuperuserManagement, UserAdmin):
    add_fieldsets = UserAdmin.add_fieldsets + ((None, {"fields": ("email",)}),)
    fieldsets = UserAdmin.fieldsets + (("Noor", {"fields": ("verified",)}),)
    list_display = ("username", "email", "verified", "is_staff", "is_active")


@admin.register(Group, site=site)
class RoleAdmin(SuperuserManagement, GroupAdmin):
    pass


class EditorialRecord(admin.ModelAdmin):
    # All editorial writes go through Noor's audited approval workflow.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Source, site=site)
class SourceAdmin(EditorialRecord):
    list_display = ("edition", "title", "language", "provider", "approved")
    search_fields = ("edition", "title")
    list_filter = ("provider", "approved")


@admin.register(Revision, site=site)
class RevisionAdmin(EditorialRecord):
    list_display = ("ref", "kind", "source", "state", "created")
    list_filter = ("kind", "state")
    search_fields = ("ref", "source__edition")


@admin.register(Event, site=site)
class EventAdmin(EditorialRecord):
    list_display = ("created", "actor", "action", "target")


@admin.register(Report, site=site)
class ReportAdmin(EditorialRecord):
    list_display = ("id", "revision", "status")
    list_filter = ("status",)
