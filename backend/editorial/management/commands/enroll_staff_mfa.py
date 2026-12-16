from django.core.management.base import BaseCommand, CommandError
from django_otp.plugins.otp_totp.models import TOTPDevice
from accounts.models import Member


class Command(BaseCommand):
    help = "Enroll staff TOTP from a private operator terminal"

    def add_arguments(self, p):
        p.add_argument("email")

    def handle(self, email, **opts):
        user = Member.objects.get(email=email, is_active=True)
        if (
            not user.is_superuser
            and not user.is_staff
            and not user.groups.filter(
                name__in=["admin", "editor", "reviewer", "publisher"]
            ).exists()
        ):
            raise CommandError("A staff role is required")
        device, new = TOTPDevice.objects.get_or_create(
            user=user, name="staff", defaults={"confirmed": False}
        )
        if device.confirmed:
            raise CommandError("Already enrolled")
        self.stdout.write(device.config_url)
        if not device.verify_token(input("Authenticator code: ")):
            raise CommandError("Invalid code")
        device.confirmed = True
        device.save(update_fields=["confirmed"])
