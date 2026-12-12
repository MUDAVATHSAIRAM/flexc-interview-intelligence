from django.core.management.base import BaseCommand

from apps.notifications.services import process_queue


class Command(BaseCommand):
    help = "Send due emails from the database-backed queue (with retries and stale-job recovery)."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        result = process_queue(options["limit"])
        self.stdout.write(self.style.SUCCESS(f"Email queue processed: {result}"))
