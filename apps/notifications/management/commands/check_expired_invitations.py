from django.core.management.base import BaseCommand

from apps.invitations.services import expire_invitations


class Command(BaseCommand):
    help = "Mark expired candidate and interviewer invitations."

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS(f"Expired invitations: {expire_invitations()}"))
