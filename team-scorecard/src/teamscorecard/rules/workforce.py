import calendar
from datetime import date, timedelta
from decimal import Decimal
from typing import TypedDict

from .calendar import (
    availability_kind,
    dates,
    is_employed,
    is_team_working_day,
    is_working_day,
    month_shift,
    planned_hours,
    schedule_label,
    upcoming_days,
)
from .engine import divide
from .facts import (
    CertificationFact,
    EngineerFact,
    EvidenceFact,
    LeavePeriodFact,
    RenewalFact,
    RenewalPersonFact,
    RequirementFact,
    ScheduleFact,
    SkillDefinitionFact,
    SkillFact,
    TeamFact,
    WeeklyStatusFact,
)


class SkillDevelopmentRow(TypedDict):
    engineer_id: str
    name: str
    skill: str
    area: str
    validated: int | None
    target: int | None
    gap: int | None
    development_action: str
    wants_to_grow: bool


class RenewalRow(TypedDict):
    cert: RenewalFact
    engineer: RenewalPersonFact
    days: int | None
    urgency: str
    active: bool


def t_shape(ratings: tuple[SkillFact, ...], areas: tuple[str, ...] = ()) -> tuple[dict, ...]:
    result = []
    for area in sorted(set(areas) | {rating.area for rating in ratings}):
        rows = [rating for rating in ratings if rating.area == area]
        entry: dict[str, object] = {
            "area": area,
            "critical_gaps": sum(rating.critical and skill_gap(rating) > 0 for rating in rows),
        }
        for field in ("self_level", "validated_level", "target_level"):
            levels = [getattr(row, field) for row in rows if getattr(row, field) is not None]
            entry[field] = max(levels, default=None)
        entry["unvalidated_self"] = max(
            (row.self_level for row in rows if row.self_level is not None and pending_validation(row)),
            default=None,
        )
        result.append(entry)
    return tuple(result)


def quarterly_record(weeks: tuple[WeeklyStatusFact, ...]) -> tuple[dict, ...]:
    groups: dict[str, list[str | None]] = {}
    for week in weeks:
        key = f"{week.week_start.year}-Q{(week.week_start.month - 1) // 3 + 1}"
        groups.setdefault(key, []).append(week.status)
    result = []
    for quarter in sorted(groups, reverse=True):
        scored = [status for status in groups[quarter] if status is not None and status != ""]
        on_track = scored.count("on_track")
        result.append(
            {
                "quarter": quarter,
                "scored": len(scored),
                "on_track": on_track,
                "percent": divide(on_track, len(scored), 100),
            }
        )
    return tuple(result)


def leave_working_days(
    e: EngineerFact, start: date, end: date, rows: dict[date, ScheduleFact]
) -> tuple[date, ...]:
    return tuple(d for d in dates(start, end) if is_working_day(e, d, rows.get(d)))


def leave_range_allowed(start: date, end: date, max_days: int) -> bool:
    return start <= end and (end - start).days <= max_days


def leave_request_window(kind: str, start: date, end: date, today: date, ahead_days: int) -> bool:
    return end <= today + timedelta(days=ahead_days) and (start >= today or kind in {"sick", "casual"})


def leave_calendar(
    engineer: EngineerFact,
    anchor: date,
    today: date,
    ahead_days: int,
    rows: dict[date, ScheduleFact],
    requests: tuple[LeavePeriodFact, ...],
) -> dict:
    if ahead_days < 0:
        raise ValueError("The leave window must not be negative.")
    month = anchor.replace(day=1)
    earliest = month_shift(today, -12)
    limit = today + timedelta(days=ahead_days)
    latest = limit.replace(day=1)
    if not earliest <= month <= latest:
        raise ValueError("Choose a calendar month within the leave window.")
    monday = engineer.team.work_week == "mon_fri"
    weeks: list[tuple[dict | None, ...]] = []
    for week in calendar.Calendar(firstweekday=0 if monday else 6).monthdayscalendar(month.year, month.month):
        cells: list[dict | None] = []
        for number in week:
            if not number:
                cells.append(None)
                continue
            day = month.replace(day=number)
            row = rows.get(day)
            status = next(
                (
                    request.status
                    for request in requests
                    if request.status in {"requested", "approved"}
                    and request.start_date <= day <= request.end_date
                ),
                "",
            )
            cells.append(
                {
                    "date": day,
                    "availability": schedule_label(engineer, day, row),
                    "planned_hours": planned_hours(engineer, day, row),
                    "request_status": status,
                    "selectable": day <= limit and not status,
                }
            )
        weeks.append(tuple(cells))
    return {
        "month": month,
        "month_end": month.replace(day=calendar.monthrange(month.year, month.month)[1]),
        "weeks": tuple(weeks),
        "weekdays": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
        if monday
        else ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"),
        "previous": month_shift(month, -1) if month > earliest else None,
        "next": month_shift(month, 1) if month < latest else None,
        "upcoming": upcoming_days(today),
    }


def leave_availability(kind: str) -> str:
    return {"sick": "sick_leave", "comp_off": "comp_off", "training": "training"}.get(kind, "annual_leave")


def available_for_cases(e: EngineerFact, day: date, row: ScheduleFact | None = None) -> bool:
    return is_employed(e, day) and (
        row.availability in {"office", "remote", "on_call"} if row else is_team_working_day(e.team, day)
    )


def staffing(
    team: TeamFact, day: date, engineers: tuple[EngineerFact, ...], rows: dict[tuple[str, date], ScheduleFact]
) -> dict:
    people = [e for e in engineers if e.active and e.team.id == team.id]
    count = sum(available_for_cases(e, day, rows.get((e.id, day))) for e in people)
    return {
        "available": count,
        "minimum": team.min_staffing,
        "below_minimum": is_team_working_day(team, day) and count < team.min_staffing,
        "estimate": not any((e.id, day) in rows for e in people),
    }


def day_roster(
    engineers: tuple[EngineerFact, ...], day: date, rows: dict[tuple[str, date], ScheduleFact]
) -> dict:
    result: dict[str, list[dict]] = {"working": [], "away": [], "off": []}
    for engineer in engineers:
        if not engineer.active or not is_employed(engineer, day):
            continue
        row = rows.get((engineer.id, day))
        availability = schedule_label(engineer, day, row)
        group = (
            "away"
            if availability_kind(availability) == "away"
            else "working"
            if is_working_day(engineer, day, row)
            else "off"
        )
        result[group].append(
            {
                "engineer_id": engineer.id,
                "name": engineer.name,
                "availability": availability,
                "planned_hours": planned_hours(engineer, day, row),
            }
        )
    return {key: tuple(value) for key, value in result.items()}


def leave_impact(
    engineer: EngineerFact,
    start: date,
    end: date,
    people: tuple[EngineerFact, ...],
    rows: dict[tuple[str, date], ScheduleFact],
) -> tuple[dict, ...]:
    result = []
    own_rows = {day: row for (identity, day), row in rows.items() if identity == engineer.id}
    for day in leave_working_days(engineer, start, end, own_rows):
        before = staffing(engineer.team, day, people, rows)
        proposed = {**rows, (engineer.id, day): ScheduleFact(day, False, Decimal(0), "annual_leave")}
        after = staffing(engineer.team, day, people, proposed)
        away = tuple(
            person.name
            for person in people
            if person.id != engineer.id
            and person.active
            and is_employed(person, day)
            and (row := rows.get((person.id, day))) is not None
            and row.availability in {"annual_leave", "sick_leave", "comp_off", "training"}
        )
        result.append(
            {
                "date": day,
                "before": before["available"],
                "after": after["available"],
                "minimum": after["minimum"],
                "below_minimum": after["below_minimum"],
                "estimate": before["estimate"],
                "away": away,
            }
        )
    return tuple(result)


def rating_matches(rating: SkillFact, view: str) -> bool:
    if view == "pending":
        return pending_validation(rating)
    if view == "gaps":
        return skill_gap(rating) > 0
    if view == "critical":
        return rating.critical and rating.validated_level is not None and rating.validated_level <= 2
    if view == "all":
        return True
    raise ValueError("Unknown skill-rating view.")


def pending_validation(rating: SkillFact) -> bool:
    return rating.self_level is not None and (
        rating.validated_on is None
        or (rating.assessed_on is not None and rating.assessed_on > rating.validated_on)
    )


def skill_gap(rating: SkillFact) -> int:
    return max(0, (rating.target_level or 0) - (rating.validated_level or 0))


def review_due(rating: SkillFact, today: date) -> bool:
    return rating.assessed_on is None or rating.assessed_on < today.replace(
        month=((today.month - 1) // 3) * 3 + 1, day=1
    )


def coverage(ratings: tuple[SkillFact, ...], level: int = 3, minimum: int | None = None) -> dict:
    count = sum((r.validated_level or 0) >= level for r in ratings)
    target = minimum if minimum is not None else 2
    candidates = sorted(
        (r for r in ratings if r.validated_level == level - 1),
        key=lambda r: (not r.wants_to_grow, -(r.self_level or 0), r.name.casefold()),
    )
    return {
        "proficient": count,
        "minimum": target,
        "below_minimum": count < target,
        "single_point_of_failure": count == 1,
        "next_in_line": tuple(candidates),
    }


def skill_analysis(
    engineers: tuple[EngineerFact, ...],
    skills: tuple[SkillDefinitionFact, ...],
    ratings: tuple[SkillFact, ...],
    level: int = 3,
) -> dict:
    people = {engineer.id for engineer in engineers}
    by_skill: dict[str, list[SkillFact]] = {skill.id: [] for skill in skills}
    relevant = tuple(r for r in ratings if r.engineer_id in people and r.skill_id in by_skill)
    for fact in relevant:
        by_skill[fact.skill_id].append(fact)
    coverage_rows = tuple(
        {"skill": skill, **coverage(tuple(by_skill[skill.id]), level, skill.minimum)} for skill in skills
    )
    rating_map = {(r.engineer_id, r.skill_id): r for r in relevant}
    matrix = []
    for engineer in engineers:
        cells = []
        for skill in skills:
            rating = rating_map.get((engineer.id, skill.id))
            cells.append(
                {
                    "skill_id": skill.id,
                    "skill": skill.name,
                    "value": rating.validated_level if rating else None,
                    "self_level": rating.self_level if rating else None,
                    "target": rating.target_level if rating else None,
                    "pending": pending_validation(rating) if rating else False,
                }
            )
        matrix.append({"engineer_id": engineer.id, "name": engineer.name, "cells": tuple(cells)})
    records: tuple[SkillDevelopmentRow, ...] = tuple(
        {
            "engineer_id": r.engineer_id,
            "name": r.name,
            "skill": r.skill_name,
            "area": r.area,
            "validated": r.validated_level,
            "target": r.target_level,
            "gap": skill_gap(r) if r.target_level is not None else None,
            "development_action": r.development_action,
            "wants_to_grow": r.wants_to_grow,
        }
        for r in relevant
    )
    gaps = tuple(
        sorted(
            (row for row in records if row["gap"] is not None and row["gap"] > 0),
            key=lambda row: (-(row["gap"] or 0), row["name"].casefold(), row["skill"].casefold()),
        )
    )
    known_gaps = tuple(skill_gap(r) for r in relevant if r.target_level is not None)
    return {
        "skills": skills,
        "skill_matrix": tuple(matrix),
        "coverage_rows": coverage_rows,
        "single_points": sum(row["single_point_of_failure"] for row in coverage_rows),
        "skills_below_minimum": sum(row["below_minimum"] for row in coverage_rows),
        "coverage_percent": divide(sum(not row["below_minimum"] for row in coverage_rows), len(skills), 100),
        "average_gap": divide(sum(known_gaps), len(known_gaps)),
        "ratings_pending": sum(pending_validation(r) for r in relevant),
        "skill_gaps": gaps,
        "growth_wishes": tuple(
            sorted(
                (row for row in records if row["wants_to_grow"]),
                key=lambda row: (row["name"].casefold(), row["skill"].casefold()),
            )
        ),
    }


def schedule_analysis(
    engineers: tuple[EngineerFact, ...],
    days: tuple[date, ...],
    rows: dict[tuple[str, date], ScheduleFact],
    availability: str = "",
) -> dict:
    matrix = []
    for engineer in engineers:
        cells = []
        for day in days:
            row = rows.get((engineer.id, day))
            label = schedule_label(engineer, day, row) if is_employed(engineer, day) else "off"
            cells.append(
                {
                    "date": day,
                    "label": label,
                    "matches": not availability or availability_kind(label) == availability,
                }
            )
        if any(cell["matches"] for cell in cells):
            matrix.append({"engineer_id": engineer.id, "name": engineer.name, "cells": tuple(cells)})
    teams = {engineer.team.id: engineer.team for engineer in engineers}
    staff = []
    daily_rates = []
    for day in days:
        available, active = 0, 0
        for team_id in sorted(teams):
            team = teams[team_id]
            people = tuple(e for e in engineers if e.team.id == team_id and is_employed(e, day))
            count = sum(available_for_cases(e, day, rows.get((e.id, day))) for e in people)
            working = is_team_working_day(team, day)
            staff.append(
                {
                    "team_id": team_id,
                    "date": day,
                    "available": count,
                    "active": len(people),
                    "minimum": team.min_staffing,
                    "working": working,
                    "percent": divide(count, len(people), 100) if working else None,
                    "below_minimum": working and count < team.min_staffing,
                    "estimate": any((e.id, day) not in rows for e in people),
                }
            )
            if working:
                available += count
                active += len(people)
        rate = divide(available, active, 100)
        if rate is not None:
            daily_rates.append(rate)
    return {
        "schedule_matrix": tuple(matrix),
        "staffing_days": tuple(staff),
        "average_availability": divide(sum(daily_rates, Decimal(0)), len(daily_rates)),
        "days_below_minimum": len({row["date"] for row in staff if row["below_minimum"]}),
    }


def next_level(level: str) -> str | None:
    return {"": "l1", "l1": "l2", "l2": "l3", "l3": None}[level]


def current_cycle(today: date) -> str:
    return f"{today.year}-H{1 if today.month <= 6 else 2}"


def candidate(level: str, cycle: str, evidence: tuple[EvidenceFact, ...]) -> bool:
    return level != "l3" and any(e.cycle == cycle for e in evidence)


def readiness(
    level: str,
    requirements: tuple[RequirementFact, ...],
    certs: tuple[CertificationFact, ...],
    evidence: tuple[EvidenceFact, ...],
    today: date,
) -> dict:
    upcoming = next_level(level)
    checklist = []
    for req in requirements:
        if req.level != upcoming:
            continue
        if req.evidence_type == "certification":
            codes = {c.casefold() for c in req.accepted_exam_codes}
            met = any(
                certification_active(c.status, c.renewal_due, today) and c.exam_code.casefold() in codes
                for c in certs
            )
        else:
            met = any(e.requirement_id == req.id and e.status == "accepted" for e in evidence)
        checklist.append({"id": req.id, "name": req.name, "mandatory": req.mandatory, "met": met})
    mandatory = [row for row in checklist if row["mandatory"]]
    percent = (
        Decimal(sum(bool(row["met"]) for row in mandatory)) / len(mandatory) * 100 if mandatory else None
    )
    return {"current_level": level, "next_level": upcoming, "percent": percent, "checklist": checklist}


def certification_active(status: str, renewal_due: date | None, today: date) -> bool:
    return status == "earned" and (renewal_due is None or renewal_due >= today)


def certification_dashboard(
    people: tuple[RenewalPersonFact, ...],
    certifications: tuple[RenewalFact, ...],
    today: date,
    tiers: tuple[str, ...],
    window_days: int = 90,
) -> dict:
    if window_days < 0:
        raise ValueError("The renewal window must not be negative.")
    population = {person.id: person for person in people}
    if any(cert.engineer_id not in population for cert in certifications):
        raise ValueError("Certifications must belong to the authorized population.")
    rows: list[RenewalRow] = []
    for cert in sorted(
        certifications,
        key=lambda row: (
            row.renewal_due or date.max,
            population[row.engineer_id].name.casefold(),
            row.exam_code,
        ),
    ):
        days = (cert.renewal_due - today).days if cert.renewal_due is not None else None
        rows.append(
            {
                "cert": cert,
                "engineer": population[cert.engineer_id],
                "days": days,
                "urgency": ""
                if days is None
                else "needs_support"
                if days <= 30
                else "watch"
                if days <= 60
                else "on_track",
                "active": certification_active(cert.status, cert.renewal_due, today),
            }
        )
    active = [row for row in rows if row["active"]]
    due = tuple(row for row in active if row["days"] is not None and 0 <= row["days"] <= window_days)
    tracks = sorted({cert.track for cert in certifications})
    coverage_rows = []
    for track in tracks:
        holders = {row["cert"].engineer_id for row in active if row["cert"].track == track}
        coverage_rows.append(
            {"track": track, "engineers": len(holders), "percent": divide(len(holders), len(population), 100)}
        )
    tier_rows = []
    for team in sorted({person.team for person in people}):
        counts = {
            tier: sum(row["engineer"].team == team and row["cert"].tier == tier for row in active)
            for tier in tiers
        }
        tier_rows.append({"team": team, "counts": counts})
    return {
        "active_count": len(active),
        "certified_percent": divide(len({row["cert"].engineer_id for row in active}), len(population), 100),
        "partner_engineers": len({row["cert"].engineer_id for row in active if row["cert"].partner_skilling}),
        "overdue": sum(
            row["days"] is not None and row["days"] < 0 and row["cert"].status in {"earned", "expired"}
            for row in rows
        ),
        "due": due,
        "coverage": tuple(coverage_rows),
        "tiers": tuple(tier_rows),
        "tier_names": tiers,
        "retiring_count": len({cert.exam_code.casefold() for cert in certifications if cert.exam_retiring}),
        "retiring": tuple(row for row in active if row["cert"].exam_retiring),
        "certifications": tuple(rows),
        "population_count": len(population),
        "window_days": window_days,
    }
