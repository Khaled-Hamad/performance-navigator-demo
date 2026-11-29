from datetime import date
from decimal import Decimal

import pytest
import time_machine

from teamscorecard.accounts.models import SecurityEvent
from teamscorecard.daylog.models import DailyLog, TimeEntry
from teamscorecard.notify.models import ReminderLog
from teamscorecard.org.models import Engineer, KpiTarget, PublicHoliday, Skill, SkillArea, Workload
from teamscorecard.rules.display import label, metric
from teamscorecard.rules.facts import SkillFact
from teamscorecard.rules.workforce import rating_matches
from teamscorecard.schedule.models import LeaveRequest, ScheduleDay
from teamscorecard.scorecards.models import CoachingNote, QualityScore, WeeklyScorecard
from teamscorecard.scorecards.services import snapshot
from teamscorecard.skills.models import SkillRating
from tests.http import response_body

pytestmark = pytest.mark.django_db


def test_trigger_history_displays_old_new_bulk_values_across_page_boundary(actors, signed_client):
    from django.db.models import F

    log = DailyLog.objects.create(engineer=actors["employee"], log_date="2026-10-29")
    for count in range(1, 53):
        DailyLog.objects.filter(pk=log.pk).update(cases_resolved=count, version=F("version") + 1)
    client = signed_client(actors["manager"])
    path = f"/console/logs/{log.pk}"
    first = client.get(path + "?record_tab=history", secure=True)
    assert first.status_code == 200 and first.context["page"].paginator.count == 53
    assert len(first.context["entries"]) == 50
    assert ("cases_resolved", 2, 3) in first.context["entries"][-1]["changes"]
    second = client.get(path + "?record_tab=history&page=2", secure=True)
    assert len(second.context["entries"]) == 3
    assert ("cases_resolved", 1, 2) in second.context["entries"][0]["changes"]
    assert b"Cases resolved" in response_body(first)
    assert client.post(path + "?record_tab=history", {}, secure=True).status_code == 403
    assert client.get(path + "?record_tab=invalid", secure=True).status_code == 400
    assert signed_client(actors["other"]).get(path + "?record_tab=history", secure=True).status_code == 403


def test_history_prefers_actual_write_context_over_stale_last_editor(actors, signed_client):
    import pghistory

    log = DailyLog.objects.create(
        engineer=actors["employee"],
        log_date="2026-10-29",
        updated_by=actors["engineer"],
    )
    actor_id = str(actors["manager"].pk)
    with pghistory.context(user=actor_id):
        DailyLog.objects.filter(pk=log.pk).update(cases_resolved=2)
    response = signed_client(actors["manager"]).get(f"/console/logs/{log.pk}?record_tab=history", secure=True)
    assert response.context["entries"][0]["actor"] == actor_id


def test_time_entry_history_is_scoped_to_its_day_and_has_typed_old_new_hours(actors, signed_client):
    log = DailyLog.objects.create(engineer=actors["employee"], log_date="2026-10-29")
    entry = TimeEntry.objects.create(
        daily_log=log,
        engineer=log.engineer,
        entry_date=log.log_date,
        category=actors["category"],
        hours=Decimal("1.25"),
    )
    TimeEntry.objects.filter(pk=entry.pk).update(hours=Decimal("2.5"))
    client = signed_client(actors["manager"])
    path = f"/console/logs/{log.pk}?record_tab=history"
    response = client.get(path + f"&entry={entry.pk}", secure=True)
    assert response.status_code == 200
    assert ("hours", "1.25 h", "2.5 h") in response.context["entries"][0]["changes"]
    foreign_log = DailyLog.objects.create(engineer=actors["outsider"], log_date="2026-10-29")
    foreign_entry = TimeEntry.objects.create(
        daily_log=foreign_log,
        engineer=foreign_log.engineer,
        entry_date=foreign_log.log_date,
        category=actors["category"],
        hours=1,
    )
    assert client.get(path + f"&entry={foreign_entry.pk}", secure=True).status_code == 404
    assert client.get(path + "&entry=invalid", secure=True).status_code == 400
    entry_id = entry.pk
    entry.delete()
    retained = client.get(path + f"&entry={entry_id}", secure=True)
    assert retained.status_code == 200 and retained.context["entries"][0]["event"] == "delete"
    lookup = signed_client(actors["ops"]).get(
        "/console/admin/audit", {"row_source": "entries", "record": entry_id}, secure=True
    )
    assert lookup.status_code == 302
    assert lookup["Location"] == f"/console/logs/{log.pk}?record_tab=history&entry={entry_id}"


def test_ops_audit_filters_pagination_csv_lookup_and_reauthentication(actors, signed_client):
    import csv
    import io

    SecurityEvent.objects.bulk_create(
        [
            SecurityEvent(
                user=actors["ops"],
                event="audit_fixture",
                detail={"resource": "logs", "sequence": n},
            )
            for n in range(52)
        ]
    )
    path = "/console/admin/audit"
    client = signed_client(actors["ops"])
    result = client.get(path, {"event": "audit_fixture", "resource": "logs"}, secure=True)
    assert result.status_code == 200 and result.context["page"].paginator.count == 52
    assert len(result.context["events"]) == 50
    assert len(client.get(path + "?event=audit_fixture&page=2", secure=True).context["events"]) == 2
    exported = client.get(path + "?event=audit_fixture&format=csv", secure=True)
    assert len(list(csv.reader(io.StringIO(response_body(exported).decode("utf-8"))))) == 53
    assert client.get(path + "?event=invalid", secure=True).status_code == 400
    assert (
        client.get(
            path, {"after": "2026-10-30T00:00:00Z", "before": "2026-10-29T00:00:00Z"}, secure=True
        ).status_code
        == 400
    )
    log = DailyLog.objects.create(engineer=actors["employee"], log_date="2026-10-29")
    lookup = client.get(path, {"row_source": "logs", "record": log.pk}, secure=True)
    assert lookup.status_code == 302 and lookup["Location"] == f"/console/logs/{log.pk}?record_tab=history"
    assert client.get(path + "?row_source=invalid&record=invalid", secure=True).status_code == 400
    reauth = signed_client(actors["ops"], reauth=False).get(path, secure=True)
    assert reauth.status_code == 302 and reauth["Location"].startswith("/accounts/reauthenticate/")
    for role in ("engineer", "manager", "leadership", "other"):
        assert signed_client(actors[role]).get(path, secure=True).status_code == 403


def test_reference_list_presets_choices_and_scope_filters(actors, signed_client):
    active = Workload.objects.create(name="Current workload")
    Workload.objects.create(name="Old workload", is_active=False)
    client = signed_client(actors["ops"])
    path = "/console/config/workloads"
    response = client.get(path, secure=True)
    assert response.context["page"].paginator.count == 2
    assert b'aria-label="Record list views"' in response_body(response)
    assert b'aria-current="page">All records' in response_body(response)
    assert [row[0] for row in client.get(path + "?view=active", secure=True).context["rows"]] == [active.pk]
    assert client.get(path + "?view=inactive", secure=True).context["page"].paginator.count == 1
    assert client.get(path + "?view=invalid", secure=True).status_code == 400
    assert client.get(path, {"search": "a" * 101}, secure=True).status_code == 400
    team_target = KpiTarget.objects.create(
        name="Team target",
        kpi="utilization",
        scope="team",
        team=actors["team"],
        target=70,
        amber=60,
        red=50,
        direction="higher_is_better",
    )
    person_target = KpiTarget.objects.create(
        name="Person target",
        kpi="utilization",
        scope="engineer",
        engineer=actors["employee"],
        target=75,
        amber=65,
        red=55,
        direction="higher_is_better",
    )
    result = client.get("/console/config/targets", {"team": actors["team"].pk}, secure=True)
    assert {row[0] for row in result.context["rows"]} == {team_target.pk, person_target.pk}
    assert (
        client.get("/console/config/targets", {"team": actors["team"].pk, "scope": "team"}, secure=True)
        .context["page"]
        .paginator.count
        == 1
    )
    assert client.get("/console/config/targets?scope=invalid", secure=True).status_code == 400
    manager = signed_client(actors["manager"])
    assert (
        manager.get("/console/engineers", {"engineer": actors["outsider"].pk}, secure=True).status_code == 400
    )
    assert (
        manager.get("/console/engineers", {"team": actors["other_team"].pk}, secure=True).status_code == 400
    )
    assert (
        manager.get("/console/engineers", {"career_level": "l1"}, secure=True).context["page"].paginator.count
        == 3
    )


def test_reference_csv_exports_every_matching_row_beyond_5000(actors, signed_client):
    import csv
    import io

    Workload.objects.bulk_create([Workload(name=f"Export reference {n:04}") for n in range(5001)])
    client = signed_client(actors["ops"])
    response = client.get(
        "/console/config/workloads", {"search": "Export reference", "format": "csv"}, secure=True
    )
    assert response.status_code == 200
    rows = list(csv.reader(io.StringIO(response_body(response).decode("utf-8"))))
    assert len(rows) == 5002 and rows[-1] == ["Export reference 5000"]
    assert (
        client.get("/console/config/workloads", {"search": "Export reference"}, secure=True)
        .context["page"]
        .paginator.count
        == 5001
    )


def test_public_directory_csv_is_complete_but_never_exports_private_contacts(actors, signed_client):
    import csv
    import io

    Engineer.objects.bulk_create(
        [
            Engineer(
                full_name=f"Export directory {n:04}",
                email=f"export-directory-{n}@example.test",
                team=actors["team"],
                job_role=actors["employee"].job_role,
                start_date="2025-01-01",
            )
            for n in range(5001)
        ]
    )
    response = signed_client(actors["engineer"]).get(
        "/directory", {"search": "Export directory", "format": "csv"}, secure=True
    )
    assert response.status_code == 200
    rows = list(csv.reader(io.StringIO(response_body(response).decode("utf-8"))))
    assert len(rows) == 5002 and rows[-1][0] == "Export directory 5000"
    assert b"@example.test" not in response_body(response)
    assert "email" not in rows[0] and "user" not in rows[0]


def test_team_configuration_has_iana_weekday_and_role_scoped_reviewers(actors, signed_client):
    client = signed_client(actors["ops"])
    form = client.get(f"/console/config/teams/{actors['team'].pk}", secure=True).context["form"]
    assert dict(form.fields["time_zone"].choices)["Africa/Cairo"] == "Africa/Cairo"
    assert "Egypt Standard Time" not in dict(form.fields["time_zone"].choices)
    assert set(form.fields["manager"].queryset.values_list("pk", flat=True)) == {actors["manager"].pk}
    assert list(form.fields["technical_advisor"].queryset) == [actors["manager"]]
    assert form.fields["working_days"].clean(["0", "4"]) == [0, 4]
    assert 'type="time"' in form["reminder_time"].as_widget()


def test_engineer360_skills_reuse_independent_editor_and_paginate_without_truncation(actors, signed_client):
    area = SkillArea.objects.create(name="Paging")
    definitions = Skill.objects.bulk_create([Skill(name=f"Page skill {n:02}", area=area) for n in range(51)])
    rows = SkillRating.objects.bulk_create(
        [
            SkillRating(engineer=actors["employee"], skill=skill, self_level=2, target_level=3)
            for skill in definitions
        ]
    )
    client = signed_client(actors["manager"])
    path = f"/console/engineers/{actors['employee'].pk}"
    first = client.get(path + "?tab=skills", secure=True)
    assert len(first.context["rating_rows"]) == 50 and first.context["ratings"].paginator.count == 51
    assert b'data-hx-target="#engineer-skill-editor"' in response_body(first)
    second = client.get(path + "?tab=skills&page=2", secure=True)
    assert len(second.context["rating_rows"]) == 1 and "tab=skills" in second.context["pagers"][0]["previous"]
    query = {"engineer": actors["employee"].pk, "skill": definitions[0].pk, "origin": "engineer360"}
    editor = client.get("/console/skills", query, secure=True)
    assert b'id="matrix-editor"' in response_body(editor)
    from urllib.parse import urlencode

    result = client.post(
        "/console/skills?" + urlencode(query),
        {
            "id": rows[0].pk,
            "version": rows[0].version,
            "validated_level": 3,
            "target_level": 4,
            "evidence": "Fictional review",
            "development_action": "Fictional development",
        },
        secure=True,
    )
    assert result.status_code == 302 and result["Location"] == path + "?tab=skills"
    rows[0].refresh_from_db()
    assert rows[0].validated_by == actors["manager"] and rows[0].validated_level == 3
    assert client.get("/console/skills?origin=engineer360", secure=True).status_code == 400
    assert client.get("/console/skills?origin=invalid", secure=True).status_code == 400
    leader = signed_client(actors["leadership"])
    assert b'data-hx-target="#engineer-skill-editor"' not in response_body(
        leader.get(path + "?tab=skills", secure=True)
    )
    new_quality = client.get(
        "/console/quality-scores",
        {
            "new": 1,
            "engineer": actors["employee"].pk,
        },
        secure=True,
    )
    assert new_quality.context["form"].initial["engineer"] == actors["employee"]
    assert (
        client.get(
            "/console/quality-scores",
            {
                "new": 1,
                "engineer": actors["outsider"].pk,
            },
            secure=True,
        ).status_code
        == 400
    )


def test_engineer360_independent_scorecard_and_private_coaching_page_controls(actors, signed_client):
    person = actors["employee"]
    from datetime import timedelta

    from django.utils import timezone

    from teamscorecard.rules import ENGINE_VERSION

    WeeklyScorecard.objects.bulk_create(
        [
            WeeklyScorecard(
                engineer=person,
                week_start=date(2026, 1, 4) + timedelta(weeks=n),
                week_end=date(2026, 1, 10) + timedelta(weeks=n),
                engine_version=ENGINE_VERSION,
                computed_at=timezone.now(),
            )
            for n in range(51)
        ]
    )
    QualityScore.objects.bulk_create(
        [QualityScore(engineer=person, month=date(2020 + n // 12, n % 12 + 1, 1)) for n in range(51)]
    )
    CoachingNote.objects.bulk_create(
        [
            CoachingNote(
                engineer=person,
                author=actors["manager"],
                title=f"Coaching {n}",
                date="2026-10-29",
                type="coaching",
                summary="Fictional development",
            )
            for n in range(51)
        ]
    )
    client = signed_client(actors["manager"])
    path = f"/console/engineers/{person.pk}"
    response = client.get(path + "?tab=scorecards&snapshot_page=2&quality_page=2", secure=True)
    assert len(response.context["snapshots"]) == len(response.context["quality_rows"]) == 1
    assert all("tab=scorecards" in pager["previous"] for pager in response.context["pagers"])
    assert f"engineer={person.pk}".encode() in response_body(response)
    assert len(client.get(path + "?tab=coaching&page=2", secure=True).context["notes"]) == 1


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_calendar_day_staffing_and_integrated_cell_keep_visible_scope_and_anchor(actors, signed_client):
    client = signed_client(actors["manager"])
    query = {"team": actors["team"].pk, "date": "2026-10-26", "day": "2026-10-29"}
    calendar = client.get("/console/calendar", query, secure=True)
    assert calendar.context["day_staffing"][0]["staff"]["estimate"]
    assert b'data-hx-target="#calendar-editor"' in response_body(calendar)
    cell_query = {
        "engineer": actors["peer_profile"].pk,
        "date": "2026-10-29",
        "origin": "calendar",
        "team": actors["team"].pk,
        "anchor": "2026-10-26",
    }
    cell = client.get("/console/calendar/cell", cell_query, secure=True)
    assert "date=2026-10-26" in cell.context["return_url"] and "day=2026-10-29" in cell.context["return_url"]
    from urllib.parse import urlencode

    path = "/console/calendar/cell?" + urlencode(cell_query)
    saved = client.post(
        path,
        {
            "version_token": 0,
            "availability": "remote",
            "planned_hours": 6,
            "notes": "Fictional handover",
        },
        secure=True,
    )
    assert saved.status_code == 302 and saved["Location"] == cell.context["return_url"]
    row = ScheduleDay.objects.get(engineer=actors["peer_profile"], date="2026-10-29")
    assert row.source == "manual" and row.planned_hours == 6
    for changed in ({"team": actors["other_team"].pk}, {"anchor": "invalid"}, {"anchor": "2026-11-22"}):
        assert client.get("/console/calendar/cell", {**cell_query, **changed}, secure=True).status_code == 400
    peer = signed_client(actors["peer"])
    public = peer.get("/console/calendar", query, secure=True)
    assert not public.context[
        "can_edit_calendar"
    ] and b'data-hx-target="#calendar-editor"' not in response_body(public)


def test_snapshot_column_labels_are_typed_and_unconfigured_status_is_blank():
    assert label(None) == label("") == "\u2014"
    assert label("fcr_pct") == "First contact resolution"
    assert metric("72", "csat_pct") == "72.0%"


def test_pure_skill_rating_views_preserve_missing_levels_and_known_gaps():
    from dataclasses import replace

    rating = SkillFact("e", "Engineer", self_level=3, validated_level=1, target_level=3, critical=True)
    assert all(rating_matches(rating, view) for view in ("pending", "gaps", "critical", "all"))
    assert not rating_matches(replace(rating, critical=False), "critical")
    assert not rating_matches(replace(rating, validated_level=None), "critical")
    assert not rating_matches(replace(rating, validated_level=3), "critical")
    assert not rating_matches(replace(rating, validated_level=3, validated_on=date(2026, 10, 29)), "pending")
    assert not rating_matches(replace(rating, target_level=None), "gaps")
    with pytest.raises(ValueError):
        rating_matches(rating, "invalid")


def test_skill_rating_presets_and_matrix_summary_share_rules_and_scope(actors, signed_client):
    area = SkillArea.objects.create(name="Systems")
    skill = Skill.objects.create(name="Diagnostics", area=area, is_critical=True, min_coverage=2)
    for engineer, self_level, level in (
        (actors["employee"], 3, 1),
        (actors["peer_profile"], 3, 3),
        (actors["outsider"], 3, 1),
    ):
        SkillRating.objects.create(
            engineer=engineer,
            skill=skill,
            self_level=self_level,
            validated_level=level,
            target_level=3,
            validated_on=date(2026, 10, 29) if level == 3 else None,
        )
    client = signed_client(actors["manager"])
    assert client.get("/console/skill-ratings", secure=True).context["page"].paginator.count == 1
    assert client.get("/console/skill-ratings?view=gaps", secure=True).context["page"].paginator.count == 1
    assert (
        client.get("/console/skill-ratings?view=critical", secure=True).context["page"].paginator.count == 1
    )
    assert client.get("/console/skill-ratings?view=all", secure=True).context["page"].paginator.count == 2
    summary = client.get("/console/skills", secure=True).context["summary"]
    assert summary["single_points"] == 1 and summary["skills_below_minimum"] == 1
    assert summary["ratings_pending"] == 1


def test_record_history_is_scoped_read_only_and_never_exposes_past_private_fields(actors, signed_client):
    row = LeaveRequest.objects.create(
        engineer=actors["employee"],
        leave_type="sick",
        start_date="2026-10-29",
        end_date="2026-10-29",
        working_days=1,
        status="requested",
        decision_comment="Private historic reason",
    )
    client = signed_client(actors["leadership"])
    path = f"/console/leave/{row.pk}"
    response = client.get(path + "?record_tab=history", secure=True)
    assert response.status_code == 200 and response.context["tracked"]
    assert response.context["entries"]
    assert b"Private historic reason" not in response_body(response) and b"sick" not in response_body(
        response
    )
    assert b"Private historic reason" not in response_body(client.get(path, secure=True))
    assert client.get(path + "?record_tab=bad", secure=True).status_code == 400
    assert client.post(path + "?record_tab=history", {}, secure=True).status_code == 403
    foreign = LeaveRequest.objects.create(
        engineer=actors["outsider"],
        leave_type="annual",
        start_date="2026-10-29",
        end_date="2026-10-29",
        working_days=1,
    )
    manager = signed_client(actors["manager"])
    assert dict(manager.get(path, secure=True).context["form"].fields["action"].choices) == {
        "approve": "Approve",
        "reject": "Reject request",
    }
    row.status = "approved"
    row.save()
    assert dict(manager.get(path, secure=True).context["form"].fields["action"].choices) == {
        "cancel": "Cancel approved leave",
    }
    assert manager.get(f"/console/leave/{foreign.pk}?record_tab=history", secure=True).status_code == 404
    card = snapshot([actors["employee"]], date(2026, 10, 18))[0]
    card_path = f"/console/scorecards/{card.pk}"
    assert (
        manager.post(
            card_path, {"version": card.version, "manager_comment": "Reviewed"}, secure=True
        ).status_code
        == 302
    )
    audit = manager.get(card_path + "?record_tab=history", secure=True)
    assert not audit.context["tracked"] and len(audit.context["entries"]) == 1
    assert manager.get(card_path + "?record_tab=bad", secure=True).status_code == 400
    assert manager.post(card_path + "?record_tab=history", {}, secure=True).status_code == 403
    quality = QualityScore.objects.create(engineer=actors["employee"], month="2026-10-01")
    assert manager.get(f"/console/quality-scores/{quality.pk}?record_tab=history", secure=True).context[
        "tracked"
    ]
    assert b"Record views" in response_body(manager.get(f"/console/quality-scores/{quality.pk}", secure=True))


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_m9_scoped_presets_level_columns_quality_names_and_coaching(actors, signed_client):
    people = [actors["employee"], actors["outsider"]]
    cards = snapshot(people, date(2026, 10, 18))
    card = cards[0]
    card.overall_status = "watch"
    card.save()
    snapshot([actors["employee"]], date(2026, 10, 11))
    snapshot([actors["employee"]], date(2026, 10, 25))
    client = signed_client(actors["manager"])
    response = client.get("/console/scorecards", secure=True)
    assert response.context["page"].paginator.count == 1
    assert "fcr_pct" in response.context["columns"]
    assert client.get("/console/scorecards?view=watch", secure=True).context["page"].paginator.count == 1
    assert client.get("/console/scorecards?view=bad", secure=True).status_code == 400
    assert (
        client.get("/console/scorecards", {"engineer": actors["outsider"].pk}, secure=True).status_code == 400
    )
    quality = QualityScore.objects.create(engineer=people[0], month="2026-10-01", csat_pct=Decimal(91))
    quality.refresh_from_db()
    assert str(quality).endswith(" - 2026-10")
    QualityScore.objects.create(engineer=people[0], month="2026-04-01")
    QualityScore.objects.create(engineer=people[1], month="2026-10-01")
    assert client.get("/console/quality-scores", secure=True).context["page"].paginator.count == 2
    recent = client.get("/console/quality-scores?view=six_months", secure=True)
    assert recent.context["page"].paginator.count == 1
    assert b"91.0%" in response_body(recent)
    for author, follow in ((actors["manager"], "2026-11-11"), (actors["ops"], "2026-11-12")):
        CoachingNote.objects.create(
            engineer=people[0],
            author=author,
            date="2026-10-29",
            title="Review",
            type="coaching",
            summary="Development",
            follow_up_date=follow,
        )
    assert client.get("/console/coaching", secure=True).context["page"].paginator.count == 1
    assert client.get("/console/coaching?view=follow_up", secure=True).context["page"].paginator.count == 1
    assert signed_client(actors["leadership"]).get("/console/coaching", secure=True).status_code == 403


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_snapshot_record_comments_recompute_independent_authority_and_stale_versions(actors, signed_client):
    card = snapshot([actors["employee"]], date(2026, 10, 18))[0]
    path = f"/console/scorecards/{card.pk}"
    client = signed_client(actors["manager"])
    assert b"Level KPIs" in response_body(client.get(path, secure=True))
    assert client.post(path, {"version": card.version, "action": "bad"}, secure=True).status_code == 400
    assert client.post(path, {"version": card.version, "action": "recompute"}, secure=True).status_code == 403
    assert (
        client.post(
            path, {"version": card.version, "manager_comment": "Agreed training"}, secure=True
        ).status_code
        == 302
    )
    card.refresh_from_db()
    assert card.manager_comment == "Agreed training"
    old_version = card.version
    ops = signed_client(actors["ops"])
    result = ops.post(path, {"version": old_version, "action": "recompute"}, secure=True)
    assert result.status_code == 302
    card.refresh_from_db()
    assert card.version == old_version + 1 and card.manager_comment == "Agreed training"
    stale = ops.post(path, {"version": old_version, "action": "recompute"}, secure=True)
    assert stale.status_code == 200 and stale.context["form"].non_field_errors()
    missing = ops.post(path, {"action": "recompute"}, secure=True)
    assert missing.status_code == 200 and missing.context["form"].non_field_errors()
    assert (
        ops.post(path, {"version": card.version, "manager_comment": "x" * 401}, secure=True).status_code
        == 200
    )
    assert (
        signed_client(actors["ops"], reauth=False)
        .post(
            path,
            {"version": card.version, "action": "recompute"},
            secure=True,
        )
        .status_code
        == 403
    )
    leader = signed_client(actors["leadership"])
    assert leader.get(path, secure=True).status_code == 200
    assert leader.post(path, {"version": card.version}, secure=True).status_code == 403
    other = snapshot([actors["outsider"]], date(2026, 10, 18))[0]
    assert client.get(f"/console/scorecards/{other.pk}", secure=True).status_code == 404


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_m10_holiday_presets_and_scoped_reminder_filters(actors, signed_client):
    for day in ("2026-10-28", "2026-10-30"):
        PublicHoliday.objects.create(name=day, date=day, office="Cairo")
    ops = signed_client(actors["ops"])
    assert ops.get("/console/config/holidays", secure=True).context["page"].paginator.count == 1
    assert ops.get("/console/config/holidays?view=all", secure=True).context["page"].paginator.count == 2
    for engineer, day, kind, channel, result in (
        (actors["employee"], "2026-10-23", "daily", "email", "sent"),
        (actors["employee"], "2026-10-22", "catch_up", "push", "failed"),
        (actors["employee"], "2026-10-29", "weekly", "push", "failed"),
        (actors["outsider"], "2026-10-29", "daily", "email", "sent"),
    ):
        ReminderLog.objects.create(
            engineer=engineer,
            date=day,
            reminder_type=kind,
            channel=channel,
            result=result,
        )
    client = signed_client(actors["manager"])
    assert client.get("/console/config/reminders", secure=True).context["page"].paginator.count == 2
    assert client.get("/console/config/reminders?view=all", secure=True).context["page"].paginator.count == 3
    response = client.get(
        "/console/config/reminders?reminder_type=weekly&channel=push&result=failed", secure=True
    )
    assert response.context["page"].paginator.count == 1
    assert client.get("/console/config/reminders?channel=invalid", secure=True).status_code == 400


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_team_today_configured_colours_scoped_chart_exports_and_review_link(actors, signed_client):
    category = actors["category"]
    category.colour = "#FFAA00"
    category.save()
    log = DailyLog.objects.create(
        engineer=actors["employee"],
        log_date=date(2026, 10, 29),
        status="submitted",
    )
    TimeEntry.objects.create(
        engineer=log.engineer,
        daily_log=log,
        entry_date=log.log_date,
        category=category,
        hours=2,
        case_number="123456789",
    )
    client = signed_client(actors["manager"])
    params = {"team": actors["team"].pk}
    response = client.get("/console", params, secure=True)
    assert response.context["category_colours"][category.name] == "#FFAA00"
    assert f"/review?team={actors['team'].pk}".encode() in response_body(response)
    for table in ("hours", "availability"):
        result = client.get("/console", {**params, "format": "csv", "table": table}, secure=True)
        assert result.status_code == 200 and actors["outsider"].full_name.encode() not in response_body(
            result
        )
    assert client.get("/console?format=csv&table=invalid", secure=True).status_code == 400


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_leave_views_scope_search_sort_csv_and_type_masking(actors, signed_client):
    for engineer, first, status in (
        (actors["employee"], "2026-11-02", "requested"),
        (actors["peer_profile"], "2026-11-01", "requested"),
        (actors["outsider"], "2026-11-01", "requested"),
        (actors["employee"], "2026-11-03", "approved"),
        (actors["employee"], "2025-11-03", "cancelled"),
    ):
        LeaveRequest.objects.create(
            engineer=engineer,
            leave_type="sick",
            start_date=first,
            end_date=first,
            working_days=1,
            status=status,
        )
    client = signed_client(actors["manager"])
    response = client.get("/console/leave?sort=-start_date", secure=True)
    assert response.context["page"].paginator.count == 2
    assert response.context["rows"][0][0].start_date == date(2026, 11, 2)
    selected = client.get("/console/leave", {"search": actors["employee"].full_name}, secure=True)
    assert selected.context["page"].paginator.count == 1
    assert client.get("/console/leave?view=upcoming", secure=True).context["page"].paginator.count == 1
    assert client.get("/console/leave?view=year", secure=True).context["page"].paginator.count == 3
    for params in (
        {"team": actors["other_team"].pk},
        {"engineer": actors["outsider"].pk},
        {"sort": "invalid"},
        {"view": "invalid"},
    ):
        assert client.get("/console/leave", params, secure=True).status_code == 400
    export = client.get("/console/leave?format=csv", secure=True)
    assert export.status_code == 200 and actors["outsider"].full_name.encode() not in response_body(export)
    leader = signed_client(actors["leadership"])
    public = leader.get("/console/leave?format=csv&sort=type", secure=True)
    assert b"sick" not in response_body(public) and b"Away" in response_body(public)
    assert leader.get("/console/leave?search=sick", secure=True).context["page"].paginator.count == 0


def test_log_record_typed_blanks_and_explicit_state_review_actions(actors, signed_client):
    row = DailyLog.objects.create(engineer=actors["employee"], log_date="2026-10-29", status="submitted")
    client = signed_client(actors["manager"])
    response = client.get(f"/console/logs/{row.pk}?queue=1", secure=True)
    assert response.status_code == 200
    assert b"None%" not in response_body(response) and b"0 h" in response_body(response)
    assert b"Save review &amp; open next" in response_body(response)
    assert dict(response.context["form"].fields["action"].choices) == {
        "approve": "Approve",
        "return": "Return for correction",
    }
    row.status = "approved"
    row.save()
    approved = client.get(f"/console/logs/{row.pk}", secure=True)
    assert dict(approved.context["form"].fields["action"].choices) == {"reopen": "Reopen approved day"}
