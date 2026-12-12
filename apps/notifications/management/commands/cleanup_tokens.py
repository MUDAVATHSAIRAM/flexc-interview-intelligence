from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.invitations.services import cleanup_tokens
from apps.reports.models import ReportAccessToken


class Command(BaseCommand):
    help = "Neutralise hashes of long-dead invitations and delete expired report access tokens."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30)

    def handle(self, *args, **options):
        cleaned = cleanup_tokens(options["days"])
        deleted, _ = ReportAccessToken.objects.filter(expires_at__lt=timezone.now() - timedelta(days=options["days"])).delete()
        self.stdout.write(self.style.SUCCESS(f"Invitation tokens cleaned: {cleaned}; report tokens deleted: {deleted}"))
