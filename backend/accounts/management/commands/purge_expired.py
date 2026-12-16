from django.core.management.base import BaseCommand
from django.contrib.sessions.models import Session
from django.utils import timezone
from accounts.models import Member, Proof, Device
from personal.models import Export


class Command(BaseCommand):
    help = "Purge expired challenges, devices, sessions, exports and accounts due for deletion"

    def handle(self, **options):
        now = timezone.now()
        for queryset in (
            Proof.objects.filter(expires__lte=now),
            Device.objects.filter(expires__lte=now),
            Session.objects.filter(expire_date__lte=now),
            Export.objects.filter(expires__lte=now),
            Member.objects.filter(is_active=False, purge_after__lte=now),
        ):
            queryset.delete()
