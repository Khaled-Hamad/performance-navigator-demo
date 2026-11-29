import re
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404

from teamscorecard.core.defaults import setting
from teamscorecard.daylog.models import DailyLog
from teamscorecard.daylog.services import normalize_entries, save_day
from teamscorecard.myday.views import engineer_today
from teamscorecard.org.models import WorkCategory
from teamscorecard.rules.calendar import day_offset, period, week_end, week_offset, week_start
from teamscorecard.rules.repository import Repository
from teamscorecard.rules.validation import quarter_hours, validate_day, validate_text
from teamscorecard.schedule.models import ScheduleDay

from .models import AssistantAction


class Tools:
    def __init__(self, user):
        from teamscorecard.org.models import Engineer

        self.user = user
        self.engineer = get_object_or_404(Engineer.objects.select_related("team"), user=user)
        self.today = engineer_today(self.engineer)

    def audit(self, action):
        AssistantAction.objects.create(user=self.user, action=action, outcome="completed")

    def my_week(self):
        repo = Repository([self.engineer], week_offset(self.today, -1), self.today)
        start = week_start(repo.engineers[str(self.engineer.pk)].team, self.today)
        self.audit("my_week")
        return repo.score(self.engineer.pk, start, self.today).payload()

    def my_scorecard(self, selected="last_week"):
        if selected not in {"last_week", "this_month"}:
            raise ValidationError("Choose last_week or this_month.")
        repo = Repository([self.engineer], day_offset(self.today, -35), self.today)
        start, end = period(
            repo.engineers[str(self.engineer.pk)].team,
            self.today,
            "month" if selected == "this_month" else "week",
        )
        self.audit("my_scorecard")
        return repo.score(self.engineer.pk, start, end).payload()

    def who_is_away(self, selected="next_week"):
        if selected not in {"this_week", "next_week"}:
            raise ValidationError("Choose this_week or next_week.")
        repo = Repository([self.engineer], self.today, self.today)
        start = week_offset(
            week_start(repo.engineers[str(self.engineer.pk)].team, self.today),
            1 if selected == "next_week" else 0,
        )
        # The projection deliberately never selects availability or leave_type.
        rows = list(
            ScheduleDay.objects.filter(
                engineer__team=self.engineer.team,
                date__range=(start, week_end(start)),
                availability__in=["annual_leave", "sick_leave", "comp_off"],
            ).values("engineer__full_name", "date")
        )
        self.audit("who_is_away")
        return [{"name": r["engineer__full_name"], "date": r["date"].isoformat()} for r in rows]

    def my_readiness(self):
        self.audit("my_readiness")
        return Repository.readiness(self.engineer, self.today)

    def preview_day_log(self, text):
        errors = validate_text(text, 2000)
        if errors:
            raise ValidationError(list(errors))
        categories = list(WorkCategory.objects.filter(is_active=True))
        entries, warnings = [], []
        text = re.sub(r"^\s*log\s+", "", text, flags=re.IGNORECASE)
        for phrase in re.split(r"[,;\n]+", text):
            phrase = phrase.strip()
            if not phrase:
                continue
            match = re.fullmatch(
                r"(?P<hours>\d+(?:\.\d+)?)\s*h(?:ours?)?\s+(?P<category>.+?)(?:\s+on\s+(?P<case>[A-Za-z0-9-]+))?",
                phrase,
                re.IGNORECASE,
            )
            if match:
                name, value, case = match["category"], match["hours"], match["case"] or ""
            else:
                parts = [p.strip() for p in phrase.split("=")]
                if len(parts) not in {2, 3}:
                    warnings.append("Unknown entry. Use 'N h category on case'.")
                    continue
                name, value = parts[:2]
                case = parts[2] if len(parts) == 3 else ""
            matches = [c for c in categories if c.name.casefold() == name.casefold()]
            if not matches:
                matches = [c for c in categories if name.casefold() in c.name.casefold()]
            if len(matches) != 1:
                warnings.append(f"Unknown or ambiguous category: {name[:60]}. Use its exact name.")
                continue
            category = matches[0]
            try:
                hours = quarter_hours(Decimal(value))
            except (ValueError, ArithmeticError):
                raise ValidationError("Enter numeric quarter-hours.") from None
            entries.append(
                {
                    "category_id": str(category.pk),
                    "category": category.name,
                    "hours": str(hours),
                    "case_number": case,
                }
            )
        validation = validate_day(
            normalize_entries(entries),
            0,
            0,
            "",
            "",
            False,
            Decimal(setting("MAX_DAY_HOURS")),
            Decimal(setting("WARN_DAY_HOURS")),
            setting("CASE_NUMBER_PATTERN"),
        )
        warnings.extend(validation.errors + validation.warnings)
        if not entries:
            warnings.append("Nothing to log.")
        self.audit("preview")
        log = DailyLog.objects.filter(engineer=self.engineer, log_date=self.today).first()
        return {
            "date": self.today.isoformat(),
            "entries": entries,
            "warnings": warnings,
            "version": log.version if log else 0,
        }

    @transaction.atomic
    def save_day_as_draft(self, day, entries, expected_version):
        if not entries:
            raise ValidationError("Preview at least one valid entry before saving.")
        type(self.engineer).objects.select_for_update().get(pk=self.engineer.pk)
        log = DailyLog.objects.select_for_update().filter(engineer=self.engineer, log_date=day).first()
        if log and log.status in {"submitted", "approved"}:
            raise PermissionDenied("This day is already submitted - change it in My Day.")
        counters = (
            {
                field: getattr(log, field)
                for field in (
                    "new_cases",
                    "cases_worked",
                    "cases_resolved",
                    "fcr_cases",
                    "backlog",
                    "escalations",
                    "collaborations",
                )
            }
            if log
            else {}
        )
        saved, warnings = save_day(
            self.user,
            self.engineer,
            day,
            expected_version,
            counters,
            entries,
            log.highlights if log else "",
            log.blockers if log else "",
        )
        self.audit("save_draft")
        return saved, warnings
