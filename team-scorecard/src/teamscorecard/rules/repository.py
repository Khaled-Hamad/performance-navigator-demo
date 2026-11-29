"""The only ORM-to-fact boundary. Callers must supply authorized engineers."""

from datetime import date

from django.db.models import Case, CharField, F, Q, Value, When, prefetch_related_objects
from django.utils import timezone

from teamscorecard.accounts.policy import has_role, managed_teams
from teamscorecard.career.models import Certification, PromotionEvidence
from teamscorecard.core.defaults import setting
from teamscorecard.daylog.models import DailyLog, TimeEntry
from teamscorecard.org.models import KpiTarget, LadderRequirement, PublicHoliday, WorkCategory
from teamscorecard.schedule.models import PRIVATE, LeaveRequest, ScheduleDay
from teamscorecard.scorecards.models import QualityScore
from teamscorecard.skills.models import SkillRating

from .analytics import LogFact, reminded_days
from .calendar import dates, day_plan, is_full_holiday, planned_hours, schedule_label, team_today
from .engine import entry_totals, evaluate
from .facts import (
    AlertSnapshotFact,
    CategoryFact,
    CertificationFact,
    DayFact,
    EngineerFact,
    EntryFact,
    EntryInput,
    EscalationFact,
    EvidenceFact,
    HolidayFact,
    LeaveDisplayFact,
    LeavePeriodFact,
    LogRecordFact,
    QualityFact,
    ReminderFact,
    RenewalFact,
    RenewalPersonFact,
    RequirementFact,
    ReviewFact,
    ScheduleFact,
    SkillDefinitionFact,
    SkillFact,
    TargetFact,
    TeamFact,
)
from .workforce import readiness


class Repository:
    @staticmethod
    def alert_facts(rows):
        return tuple(
            AlertSnapshotFact(row.week_start, row.utilization_pct, row.backlog_end, row.compliance_pct)
            for row in rows
        )

    def __init__(self, engineers, start: date, end: date, now=None, *, schedule_only=False, viewer=None):
        self.start, self.end = start, end
        self.now = now or timezone.now()
        self._day_facts: dict[str, tuple[DayFact, ...]] = {}
        self.people = list(engineers)
        ids = [e.pk for e in self.people]
        self.holidays = tuple(
            HolidayFact(h.date, h.office, h.half_day) for h in PublicHoliday.objects.filter(is_active=True)
        )
        self.engineers = {str(e.pk): self.engineer_fact(e, self.holidays) for e in self.people}
        schedule_rows = ScheduleDay.objects.filter(engineer_id__in=ids, date__range=(start, end))
        if viewer is not None:
            schedule_rows = schedule_rows.defer("availability", "notes").annotate(
                public_availability=self.schedule_availability(viewer)
            )
        self.schedules = {
            (str(r.engineer_id), r.date): ScheduleFact(
                r.date,
                r.is_working,
                r.planned_hours,
                r.public_availability if viewer is not None else r.availability,
            )
            for r in schedule_rows
        }
        if schedule_only:
            return
        self._dates = dates(start, end)
        self.lookback = setting("QUALITY_LOOKBACK_MONTHS")
        self.logs = {
            (str(row[1]), row[2]): LogRecordFact(*row)
            for row in DailyLog.objects.filter(engineer_id__in=ids, log_date__range=(start, end)).values_list(
                "pk",
                "engineer_id",
                "log_date",
                "status",
                "planned_hours",
                "new_cases",
                "cases_resolved",
                "fcr_cases",
                "backlog",
                "escalations",
                "total_hours",
                "productive_hours",
                "highlights",
                "blockers",
                "review_comment",
            )
        }
        category_rows = list(WorkCategory.objects.all())
        self.category_colours = {row.name: row.colour for row in category_rows}
        categories = {
            row.pk: CategoryFact(
                row.name, row.group, row.is_productive, row.counts_as_training, row.counts_as_mentorship
            )
            for row in category_rows
        }
        self.entries: dict[object, list[EntryFact]] = {}
        for log_id, category_id, hours in TimeEntry.objects.filter(
            engineer_id__in=ids, entry_date__range=(start, end)
        ).values_list("daily_log_id", "category_id", "hours"):
            self.entries.setdefault(log_id, []).append(EntryFact(hours, categories[category_id]))
        self.targets = tuple(
            TargetFact(
                r.kpi,
                r.scope,
                str(r.engineer_id or r.job_role_id or r.team_id),
                r.target,
                r.amber,
                r.red,
                r.direction,
                r.effective_from,
                r.effective_to,
                r.is_active,
            )
            for r in KpiTarget.objects.filter(is_active=True)
        )
        self.quality = tuple(
            QualityFact(str(engineer_id), month, csat, audit)
            for engineer_id, month, csat, audit in QualityScore.objects.filter(
                engineer_id__in=ids
            ).values_list("engineer_id", "month", "csat_pct", "quality_audit_pct")
        )
        self._quality_index: dict[str, list[QualityFact]] = {}
        for quality in self.quality:
            self._quality_index.setdefault(quality.engineer_id, []).append(quality)
        self._target_index: dict[tuple[str, str], list[TargetFact]] = {}
        for target in self.targets:
            self._target_index.setdefault((target.scope, target.owner_id), []).append(target)

    @staticmethod
    def schedule_availability(viewer):
        if has_role(viewer, "ops_admin"):
            return F("availability")
        allowed = Q(engineer__user=viewer) | Q(engineer__team__in=managed_teams(viewer))
        return Case(
            When(Q(availability__in=PRIVATE) & ~allowed, then=Value("Away")),
            default=F("availability"),
            output_field=CharField(),
        )

    @staticmethod
    def engineer_fact(e, holidays=None):
        team = e.team
        fact = Repository.team_fact(team, holidays)
        return EngineerFact(
            str(e.pk),
            fact,
            str(e.job_role_id),
            e.start_date,
            e.left_on,
            e.capacity_hours,
            e.full_name,
            e.career_level,
            e.is_active,
        )

    @staticmethod
    def team_fact(team, holidays=None):
        if holidays is None:
            holidays = tuple(
                HolidayFact(h.date, h.office, h.half_day)
                for h in PublicHoliday.objects.filter(is_active=True)
            )
        return TeamFact(
            str(team.pk),
            team.office,
            team.time_zone,
            team.work_week,
            tuple(team.working_days),
            team.standard_hours,
            holidays,
            team.min_staffing,
        )

    def day_facts(self, engineer_id) -> tuple[DayFact, ...]:
        key = str(engineer_id)
        if key in self._day_facts:
            return self._day_facts[key]
        e = self.engineers[key]
        today = team_today(e.team, self.now)
        empty_hours = entry_totals(())
        result = []
        for day in self._dates:
            row = self.schedules.get((e.id, day))
            log = self.logs.get((e.id, day))
            final = log if log and log.status in {"submitted", "approved"} else None
            working, hours = day_plan(e, day, row, log.planned_hours if log else None)
            result.append(
                DayFact(
                    e.id,
                    day,
                    working,
                    hours,
                    log.status if log else None,
                    final is not None,
                    working and (day < today or (day == today and final is not None)),
                    new_cases=final.new_cases if final else 0,
                    cases_resolved=final.cases_resolved if final else 0,
                    fcr_cases=final.fcr_cases if final else 0,
                    backlog=final.backlog if final else 0,
                    escalations=final.escalations if final else 0,
                    **(entry_totals(tuple(self.entries.get(final.pk, []))) if final else empty_hours),
                )
            )
        self._day_facts[key] = tuple(result)
        return self._day_facts[key]

    def score(self, engineer_id, start=None, end=None, *, include_detail=True):
        key = str(engineer_id)
        engineer = self.engineers[key]
        start, end = start or self.start, end or self.end
        first = max(0, (start - self.start).days)
        last = max(0, (end - self.start).days + 1)
        targets = (
            tuple(
                target
                for scope, owner in (
                    ("engineer", engineer.id),
                    ("role", engineer.job_role_id),
                    ("team", engineer.team.id),
                )
                for target in self._target_index.get((scope, owner), ())
            )
            if include_detail
            else ()
        )
        return evaluate(
            engineer,
            self.day_facts(key)[first:last],
            targets,
            tuple(self._quality_index.get(key, ())),
            start,
            end,
            self.lookback,
            include_detail=include_detail,
        )

    def raw_log_facts(self, start, end):
        return tuple(
            LogFact(
                str(log.engineer_id),
                log.log_date,
                log.status,
                log.total_hours,
                log.productive_hours,
                self.day_facts(log.engineer_id)[(log.log_date - self.start).days].is_working,
                len(self.entries.get(log.pk, [])),
            )
            for log in self.logs.values()
            if start <= log.log_date <= end
        )

    def reminded_days(self, start, end):
        return reminded_days(self.reminder_facts(start, end))

    def reminder_facts(self, start, end):
        from teamscorecard.notify.models import ReminderLog

        return tuple(
            ReminderFact(str(engineer_id), day, kind, result)
            for engineer_id, day, kind, result in ReminderLog.objects.filter(
                engineer__in=self.people,
                date__range=(start, end),
            ).values_list("engineer_id", "date", "reminder_type", "result")
        )

    def escalation_facts(self, start, end):
        return tuple(
            EscalationFact(workload or primary_queue or "Not specified", number, hours)
            for workload, primary_queue, number, hours in TimeEntry.objects.filter(
                engineer__in=self.people,
                entry_date__range=(start, end),
                daily_log__status__in=["submitted", "approved"],
                category__counts_as_escalation=True,
            ).values_list("workload__name", "engineer__primary_queue__name", "case_number", "hours")
        )

    @staticmethod
    def leave_periods(engineer, start, end):
        return tuple(
            LeavePeriodFact(first, last, status)
            for first, last, status in LeaveRequest.objects.filter(
                engineer=engineer, start_date__lte=end, end_date__gte=start
            ).values_list("start_date", "end_date", "status")
        )

    @staticmethod
    def next_holiday(engineer, today):
        return (
            PublicHoliday.objects.filter(
                is_active=True, office__iexact=engineer.team.office.strip(), date__gte=today
            )
            .order_by("date", "name")
            .first()
        )

    @staticmethod
    def review_fact(log):
        prefetch_related_objects([log], "entries__category")
        return ReviewFact(
            log.total_hours,
            log.planned_hours,
            log.cases_resolved,
            log.fcr_cases,
            log.blockers,
            log.highlights,
            tuple(
                EntryInput(
                    str(row.category_id),
                    row.hours,
                    row.category.is_productive,
                    row.category.requires_case,
                    row.case_number,
                    row.notes,
                )
                for row in log.entries.all()
            ),
        )

    @staticmethod
    def review_candidates(rows):
        for log in rows.prefetch_related("entries__category").iterator(chunk_size=100):
            yield log.pk, Repository.review_fact(log)

    def schedule_metadata(self, engineer_id):
        if str(engineer_id) not in self.engineers:
            raise ValueError("Choose an engineer in the loaded scope.")
        return {
            row["date"]: row
            for row in ScheduleDay.objects.filter(
                engineer_id=engineer_id, date__range=(self.start, self.end)
            ).values("date", "shift__name", "shift__start", "shift__end", "start_at", "end_at")
        }

    def schedule_table(self, engineer_id, days):
        engineer = self.engineers[str(engineer_id)]
        metadata = self.schedule_metadata(engineer_id)
        return [
            {
                "date": day,
                "availability": schedule_label(engineer, day, self.schedules.get((engineer.id, day))),
                "planned_hours": planned_hours(engineer, day, self.schedules.get((engineer.id, day))),
                "holiday": is_full_holiday(engineer.team, day),
                "shift_name": metadata.get(day, {}).get("shift__name"),
                "shift_start": metadata.get(day, {}).get("shift__start"),
                "shift_end": metadata.get(day, {}).get("shift__end"),
                "start_at": metadata.get(day, {}).get("start_at"),
                "end_at": metadata.get(day, {}).get("end_at"),
            }
            for day in days
        ]

    def planner_metadata(self, *, include_notes=False):
        fields = ["pk", "engineer_id", "date", "source", "shift__name"]
        if include_notes:
            fields.append("notes")
        return {
            (str(row["engineer_id"]), row["date"]): row
            for row in ScheduleDay.objects.filter(
                engineer_id__in=self.engineers, date__range=(self.start, self.end)
            ).values(*fields)
        }

    @staticmethod
    def productive_categories():
        from teamscorecard.org.models import WorkCategory

        return frozenset(WorkCategory.objects.filter(is_productive=True).values_list("name", flat=True))

    @staticmethod
    def renewal_people(engineers):
        return tuple(RenewalPersonFact(str(e.pk), e.full_name, e.team.name) for e in engineers)

    @staticmethod
    def renewal_facts(certifications):
        return tuple(
            RenewalFact(str(pk), str(engineer_id), *fields)
            for pk, engineer_id, *fields in certifications.values_list(
                "pk",
                "engineer_id",
                "exam_code",
                "title",
                "tier",
                "track__name",
                "status",
                "renewal_due",
                "partner_skilling",
                "exam_retiring",
            )
        )

    @staticmethod
    def leave_reason(viewer):
        allowed = Q(engineer__user=viewer) | Q(engineer__team__in=managed_teams(viewer))
        return (
            F("leave_type")
            if has_role(viewer, "ops_admin")
            else Case(
                When(allowed, then=F("leave_type")),
                default=Value("Away"),
                output_field=CharField(),
            )
        )

    def upcoming_leave(self, viewer, today):
        return tuple(
            LeaveDisplayFact(str(engineer), name, kind, first, last, working, status)
            for engineer, name, kind, first, last, working, status in LeaveRequest.objects.filter(
                engineer__in=self.people,
                end_date__gte=today,
                status__in=["requested", "approved"],
            )
            .annotate(visible_type=self.leave_reason(viewer))
            .order_by("start_date", "engineer_id", "pk")
            .values_list(
                "engineer_id",
                "engineer__full_name",
                "visible_type",
                "start_date",
                "end_date",
                "working_days",
                "status",
            )
        )

    @staticmethod
    def skill_definitions(area=None, critical=False):
        from teamscorecard.org.models import Skill

        rows = Skill.objects.filter(is_active=True, area__is_active=True)
        if area is not None:
            rows = rows.filter(area=area)
        if critical:
            rows = rows.filter(is_critical=True)
        return tuple(
            SkillDefinitionFact(str(pk), name, area_name, is_critical, minimum)
            for pk, name, area_name, is_critical, minimum in rows.order_by("name", "pk").values_list(
                "pk",
                "name",
                "area__name",
                "is_critical",
                "min_coverage",
            )
        )

    @staticmethod
    def skill_facts(ratings):
        return tuple(
            SkillFact(
                str(r.engineer_id),
                r.engineer.full_name,
                r.self_level,
                r.validated_level,
                r.target_level,
                r.wants_to_grow,
                r.assessed_on,
                r.validated_on,
                r.skill.area.name,
                r.skill.name,
                r.skill.is_critical,
                str(r.skill_id),
                r.development_action,
            )
            for r in ratings
        )

    @staticmethod
    def readiness(engineer, today):
        requirements = tuple(
            RequirementFact(
                str(r.pk), r.name, r.level, r.evidence_type, r.mandatory, tuple(r.accepted_exam_codes)
            )
            for r in LadderRequirement.objects.filter(is_active=True)
        )
        certs = tuple(
            CertificationFact(c.exam_code, c.status, c.renewal_due)
            for c in Certification.objects.filter(engineer=engineer)
        )
        evidence = tuple(
            EvidenceFact(str(e.requirement_id), e.status, e.cycle)
            for e in PromotionEvidence.objects.filter(engineer=engineer)
        )
        return readiness(engineer.career_level, requirements, certs, evidence, today)

    @staticmethod
    def ratings(engineers):
        return SkillRating.objects.filter(engineer__in=engineers).select_related(
            "engineer", "skill", "skill__area"
        )

    @staticmethod
    def profile_shape(engineer):
        from teamscorecard.org.models import SkillArea

        from .workforce import t_shape

        return t_shape(
            Repository.skill_facts(
                Repository.ratings([engineer]).filter(skill__is_active=True, skill__area__is_active=True)
            ),
            tuple(SkillArea.objects.filter(is_active=True).values_list("name", flat=True)),
        )

    @staticmethod
    def track_record(engineer):
        from .facts import WeeklyStatusFact
        from .workforce import quarterly_record

        return quarterly_record(
            tuple(
                WeeklyStatusFact(row.week_start, row.overall_status)
                for row in engineer.weeklyscorecard_set.order_by("-week_start")[:156]
            )
        )

    @staticmethod
    def candidate_for(engineer, cycle):
        from .workforce import candidate

        return candidate(
            engineer.career_level,
            cycle,
            tuple(
                EvidenceFact(str(row.requirement_id), row.status, row.cycle)
                for row in engineer.promotionevidence_set.all()
            ),
        )

    @staticmethod
    def leave_impact(leave):
        from teamscorecard.org.models import Engineer

        from .workforce import leave_impact

        people = list(Engineer.objects.filter(team=leave.engineer.team).select_related("team"))
        repo = Repository(people, leave.start_date, leave.end_date, schedule_only=True)
        return leave_impact(
            repo.engineers[str(leave.engineer_id)],
            leave.start_date,
            leave.end_date,
            tuple(repo.engineers.values()),
            repo.schedules,
        )
