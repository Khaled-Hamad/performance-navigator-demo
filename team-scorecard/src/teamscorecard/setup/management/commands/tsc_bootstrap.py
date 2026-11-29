from django.conf import settings
from django.core.management import BaseCommand, call_command
from django.core.management.base import CommandError
from django.utils import timezone

from teamscorecard.accounts.models import Invitation, User
from teamscorecard.accounts.services import issue_invitation
from teamscorecard.core.models import AppSetting
from teamscorecard.setup.seed import pilot_data, reference_data, sample_data


class Command(BaseCommand):
    help = "Idempotent migrations, roles, reference data and first admin invitation."

    def add_arguments(self, parser):
        parser.add_argument("--admin-email")
        parser.add_argument("--update", action="store_true")
        parser.add_argument("--sample-data", action="store_true")
        parser.add_argument("--sample-accounts", action="store_true")
        parser.add_argument("--me-as-engineer", action="store_true")

    def handle(self, *args, **options):
        if settings.APP_ENV == "production" and (
            options["sample_data"] or options["sample_accounts"] or options["me_as_engineer"]
        ):
            raise CommandError("Sample data and sample accounts are forbidden in production.")
        if options["me_as_engineer"] and not options["admin_email"]:
            raise CommandError("--me-as-engineer requires --admin-email.")
        call_command("migrate", interactive=False, verbosity=0)
        reference_data()
        self.stdout.write("Schema / roles / settings / reference data: created or preserved")
        people = (
            sample_data(timezone.now().date()) if options["sample_data"] or options["sample_accounts"] else []
        )
        if options["me_as_engineer"]:
            pilot_data(options["admin_email"], timezone.now().date())
        invitations = (
            [
                (
                    options["admin_email"],
                    ["ops_admin", "team_manager", "engineer"] if options["me_as_engineer"] else ["ops_admin"],
                )
            ]
            if options["admin_email"]
            else []
        )
        if options["sample_accounts"]:
            invitations += [
                (e.email, ["engineer", "team_manager"] if e.alias == "mariam" else ["engineer"])
                for e in people
            ]
        for email, roles in invitations:
            if (
                User.objects.filter(email__iexact=email).exists()
                or Invitation.objects.filter(
                    email__iexact=email,
                    accepted_at__isnull=True,
                    revoked_at__isnull=True,
                    expires_at__gt=timezone.now(),
                ).exists()
            ):
                self.stdout.write("Invitation: existing account or active invitation preserved")
                continue
            row, token = issue_invitation(email, roles)
            if options["me_as_engineer"] and email == options["admin_email"]:
                AppSetting.objects.update_or_create(
                    key="pilot_invitation_id", defaults={"value": str(row.pk)}
                )
            link = f"{settings.APP_BASE_URL}/accounts/invitation/{token}"
            # The raw invitation is displayed exactly once, never written to logs or database.
            self.stdout.write(f"Accept invitation (displayed once): {link}")
            if settings.EMAIL_HOST:
                from django.core.mail import send_mail

                send_mail(
                    "You're invited to Team ScoreCard",
                    f"Accept your invitation within 72 hours: {link}",
                    settings.DEFAULT_FROM_EMAIL,
                    [row.email],
                )
        self.stdout.write(
            "Next: accept invitation, enrol MFA (two authenticators for Ops), configure channels, confirm readiness."
        )
