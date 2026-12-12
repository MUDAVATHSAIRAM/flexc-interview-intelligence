from django.core.management.base import BaseCommand

from apps.evaluations.template_services import load_initial_templates


class Command(BaseCommand):
    help = "Create the three initial job roles and evaluation templates (idempotent)."

    def handle(self, *args, **options):
        created = load_initial_templates()
        self.stdout.write(self.style.SUCCESS(f"Initial templates ready ({created} created)."))
