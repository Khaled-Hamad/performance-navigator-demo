from django.core.management import BaseCommand, CommandError

from teamscorecard.console.admin_views import readiness_checks


class Command(BaseCommand):
    help = "Print go-live checks and fail if any check is unverified."

    def handle(self, *args, **options):
        checks = readiness_checks()
        for label, good in checks:
            self.stdout.write(f"{'PASS' if good else 'UNVERIFIED'} | {label}")
        if not all(good for _, good in checks):
            raise CommandError("Go-live gates are not all verified. Production release is blocked.")
