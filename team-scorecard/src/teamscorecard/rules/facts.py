from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from types import MappingProxyType
from uuid import UUID

ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class CategoryFact:
    name: str
    group: str
    is_productive: bool
    counts_as_training: bool
    counts_as_mentorship: bool


@dataclass(frozen=True, slots=True)
class EntryFact:
    hours: Decimal
    category: CategoryFact


@dataclass(frozen=True, slots=True)
class EscalationFact:
    workload: str
    case_number: str
    hours: Decimal


@dataclass(frozen=True, slots=True)
class ReminderFact:
    engineer_id: str
    date: date
    reminder_type: str
    result: str


@dataclass(frozen=True, slots=True)
class EntryInput:
    category_id: str
    hours: Decimal
    productive: bool
    requires_case: bool
    case_number: str = ""
    notes: str = ""
    severity: str = ""
    workload_id: str = ""


@dataclass(frozen=True, slots=True)
class ReviewFact:
    total_hours: Decimal
    planned_hours: Decimal
    cases_resolved: int
    fcr_cases: int
    blockers: str
    highlights: str
    entries: tuple[EntryInput, ...]


@dataclass(frozen=True, slots=True)
class LogRecordFact:
    pk: UUID
    engineer_id: UUID
    log_date: date
    status: str
    planned_hours: Decimal
    new_cases: int
    cases_resolved: int
    fcr_cases: int
    backlog: int
    escalations: int
    total_hours: Decimal
    productive_hours: Decimal
    highlights: str
    blockers: str
    review_comment: str

    def get_status_display(self) -> str:
        return {
            "draft": "Draft",
            "submitted": "Submitted",
            "returned": "Returned for correction",
            "approved": "Approved",
        }[self.status]


@dataclass(frozen=True)
class HolidayFact:
    date: date
    office: str
    half_day: bool = False


@dataclass(frozen=True)
class TeamFact:
    id: str
    office: str
    time_zone: str
    work_week: str = "sun_thu"
    working_days: tuple[int, ...] = ()
    standard_hours: Decimal | None = Decimal(8)
    holidays: tuple[HolidayFact, ...] = ()
    min_staffing: int = 3


@dataclass(frozen=True)
class EngineerFact:
    id: str
    team: TeamFact
    job_role_id: str = ""
    start_date: date | None = None
    left_on: date | None = None
    capacity_hours: Decimal | None = None
    name: str = ""
    career_level: str = ""
    active: bool = True


@dataclass(frozen=True)
class ScheduleFact:
    date: date
    is_working: bool
    planned_hours: Decimal | None
    availability: str


@dataclass(frozen=True)
class LeavePeriodFact:
    start_date: date
    end_date: date
    status: str


@dataclass(frozen=True, slots=True)
class DayFact:
    engineer_id: str
    date: date
    is_working: bool
    planned_hours: Decimal
    log_status: str | None
    is_final: bool
    is_due: bool
    new_cases: int = 0
    cases_resolved: int = 0
    fcr_cases: int = 0
    backlog: int | None = None
    escalations: int = 0
    hours_total: Decimal = ZERO
    hours_productive: Decimal = ZERO
    hours_case_work: Decimal = ZERO
    hours_training: Decimal = ZERO
    hours_mentorship: Decimal = ZERO
    hours_by_category: Mapping[str, Decimal] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self):
        object.__setattr__(self, "hours_by_category", MappingProxyType(dict(self.hours_by_category)))


@dataclass(frozen=True)
class TargetFact:
    kpi: str
    scope: str
    owner_id: str
    target: Decimal
    amber: Decimal
    red: Decimal
    direction: str = "higher_is_better"
    effective_from: date | None = None
    effective_to: date | None = None
    active: bool = True


@dataclass(frozen=True)
class AlertSnapshotFact:
    week_start: date
    utilization: Decimal | None
    backlog: int | None
    compliance: Decimal | None


@dataclass(frozen=True)
class QualityFact:
    engineer_id: str
    month: date
    csat_pct: Decimal | None
    quality_audit_pct: Decimal | None


@dataclass(frozen=True, slots=True)
class LeaveDisplayFact:
    engineer_id: str
    name: str
    leave_type: str
    start_date: date
    end_date: date
    working_days: int
    status: str


@dataclass(frozen=True, slots=True)
class SkillDefinitionFact:
    id: str
    name: str
    area: str
    critical: bool
    minimum: int | None


@dataclass(frozen=True)
class SkillFact:
    engineer_id: str
    name: str
    self_level: int | None = None
    validated_level: int | None = None
    target_level: int | None = None
    wants_to_grow: bool = False
    assessed_on: date | None = None
    validated_on: date | None = None
    area: str = ""
    skill_name: str = ""
    critical: bool = False
    skill_id: str = ""
    development_action: str = ""


@dataclass(frozen=True)
class RequirementFact:
    id: str
    name: str
    level: str
    evidence_type: str
    mandatory: bool
    accepted_exam_codes: tuple[str, ...] = ()


@dataclass(frozen=True)
class CertificationFact:
    exam_code: str
    status: str
    renewal_due: date | None


@dataclass(frozen=True)
class RenewalPersonFact:
    id: str
    name: str
    team: str


@dataclass(frozen=True)
class RenewalFact:
    id: str
    engineer_id: str
    exam_code: str
    title: str
    tier: str
    track: str
    status: str
    renewal_due: date | None
    partner_skilling: bool
    exam_retiring: bool


@dataclass(frozen=True)
class EvidenceFact:
    requirement_id: str
    status: str
    cycle: str


@dataclass(frozen=True)
class WeeklyStatusFact:
    week_start: date
    status: str | None
