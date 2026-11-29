from datetime import date

from django.core.management import BaseCommand, CommandError

from teamscorecard.org.models import Engineer
from teamscorecard.rules.calendar import week_offset, week_start
from teamscorecard.rules.repository import Repository
from teamscorecard.scorecards.services import snapshot


class Command(BaseCommand):
    help = "Recompute weekly snapshots idempotently; preserve acknowledgements and manager comments."

    def add_arguments(self, parser):
        parser.add_argument("--from", dest="start", type=date.fromisoformat, required=True)
        parser.add_argument("--to", dest="end", type=date.fromisoformat, required=True)
        parser.add_argument("--team")

    def handle(self, *args, **options):
        if options["end"] < options["start"]:
            raise CommandError("--to must not precede --from.")
        people = Engineer.objects.select_related("team")
        if options["team"]:
            people = people.filter(team__name=options["team"])
        count = 0
        for engineer in people:
            start = week_start(Repository.team_fact(engineer.team), options["start"])
            while start <= options["end"]:
                count += len(snapshot([engineer], start))
                start = week_offset(start, 1)
        self.stdout.write(f"{count} snapshots recomputed.")
