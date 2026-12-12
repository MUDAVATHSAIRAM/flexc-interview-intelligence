from django.core.management.base import BaseCommand

from apps.notifications.reminders import generate_all


class Command(BaseCommand):
    help = "Queue due registration, interview and overdue-feedback reminders (idempotent)."

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS(f"Reminders queued: {generate_all()}"))
