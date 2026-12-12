from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Run every scheduled job once: expire invitations, generate reminders, process the email queue."

    def handle(self, *args, **options):
        call_command("check_expired_invitations")
        call_command("generate_reminders")
        call_command("process_email_queue")
