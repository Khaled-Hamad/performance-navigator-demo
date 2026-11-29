from django.core.management import BaseCommand
from django.db import transaction
from django.utils import timezone

from teamscorecard.accounts.models import User
from teamscorecard.accounts.services import revoke_sessions
from teamscorecard.org.models import Engineer


class Command(BaseCommand):
    help = "Delete only marked example.com sample engineers and their domain records; deactivate linked accounts."

    @transaction.atomic
    def handle(self, *args, **options):
        rows = Engineer.objects.filter(is_sample=True, email__iendswith="@example.com")
        for user in User.objects.filter(engineer__in=rows):
            revoke_sessions(user)
            user.is_active = False
            user.save(update_fields=["is_active"])
            user.apitoken_set.update(revoked_at=timezone.now())
        count = rows.count()
        rows.delete()
        self.stdout.write(
            f"Removed {count} sample engineers. Reference rows and append-only audit history preserved."
        )
