from datetime import date

from django.conf import settings
from django.core.management import BaseCommand, CommandError
from django.utils import timezone

from teamscorecard.jobs.models import JobRun
from teamscorecard.jobs.tasks import housekeeping, run_job
from teamscorecard.org.models import SupportTeam


class Command(BaseCommand):
    help = "Run a job explicitly with a stable manual slot; notification delivery remains real."

    def add_arguments(self, parser):
        parser.add_argument("code", choices=[f"F{i}" for i in range(1, 11)] + ["housekeeping"])
        parser.add_argument("--team")
        parser.add_argument("--date", type=date.fromisoformat)
        parser.add_argument("--week-start", type=date.fromisoformat)
        parser.add_argument("--simulate-failure", action="store_true")

    def handle(self, *args, **options):
        if options["simulate_failure"] and settings.APP_ENV != "staging":
            raise CommandError("Forced failure is allowed only in staging.")
        if options["code"] == "F7":
            raise CommandError(
                "F7 is event-driven. Use the leave request and independent decision workflows."
            )
        if options["code"] == "housekeeping":
            result = housekeeping(timezone.now().timestamp())
            self.stdout.write(f"Housekeeping: {result}")
            return
        teams = SupportTeam.objects.filter(is_active=True)
        if options["team"]:
            teams = teams.filter(name=options["team"])
        if not teams.exists():
            raise CommandError("No matching active team.")
        for team in teams:
            from teamscorecard.rules.calendar import team_today
            from teamscorecard.rules.repository import Repository

            day = (
                options["week_start"]
                or options["date"]
                or team_today(Repository.team_fact(team), timezone.now())
            )
            run, _ = JobRun.objects.get_or_create(
                job_code=options["code"],
                team=team,
                run_date=day,
                slot="manual",
                defaults={"status": "queued"},
            )
            result = run_job(run.pk, simulate_failure=options["simulate_failure"])
            self.stdout.write(f"{team.name}: {result}")
