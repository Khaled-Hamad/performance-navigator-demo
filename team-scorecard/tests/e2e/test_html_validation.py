import json
import os
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone

from tests.http import response_body

pytestmark = [pytest.mark.e2e, pytest.mark.django_db]


def test_actual_rendered_key_pages_with_nu_validator(actors, signed_client, tmp_path):
    java = os.environ.get("JAVA_BINARY")
    classpath = os.environ.get("NU_VALIDATOR_CLASSPATH")
    if not java or not classpath:
        pytest.fail("Set verified JAVA_BINARY and NU_VALIDATOR_CLASSPATH; HTML validation cannot be skipped.")
    from teamscorecard.career.models import Certification, PromotionEvidence
    from teamscorecard.daylog.models import DailyLog, TimeEntry
    from teamscorecard.jobs.models import JobRun
    from teamscorecard.notify.models import ReminderLog
    from teamscorecard.org.models import CertTrack, KpiTarget, Skill, SkillArea
    from teamscorecard.rules.operations import record_windows
    from teamscorecard.rules.repository import Repository
    from teamscorecard.schedule.models import LeaveRequest, ScheduleDay
    from teamscorecard.scorecards.models import CoachingNote, QualityScore
    from teamscorecard.scorecards.services import snapshot
    from teamscorecard.skills.models import SkillRating

    log = DailyLog.objects.create(
        engineer=actors["employee"],
        log_date=timezone.now().date() - timedelta(days=1),
        status="submitted",
        total_hours=8,
        productive_hours=8,
        cases_resolved=2,
        fcr_cases=1,
    )
    actors["category"].counts_as_escalation = True
    actors["category"].save()
    DailyLog.objects.create(
        engineer=actors["peer_profile"],
        log_date=log.log_date,
        status="draft",
        total_hours=13,
    )
    ReminderLog.objects.create(
        engineer=log.engineer,
        date=log.log_date,
        reminder_type="daily",
        channel="email",
        result="sent",
    )
    TimeEntry.objects.create(
        daily_log=log,
        engineer=log.engineer,
        entry_date=log.log_date,
        category=actors["category"],
        hours=8,
        case_number="2610290040005678",
    )
    QualityScore.objects.create(
        engineer=actors["employee"], month=timezone.now().date().replace(day=1), csat_pct=95
    )
    CoachingNote.objects.create(
        engineer=actors["employee"],
        author=actors["manager"],
        date=log.log_date,
        title="Fictional shared check-in",
        type="one_on_one",
        summary="Fixture summary",
        agreed_actions="Practice the handoff.\nReview the outcome.",
        follow_up_date=log.log_date + timedelta(days=14),
        shared_with_engineer=True,
    )

    skill = Skill.objects.create(name="Fictional HTML skill", area=SkillArea.objects.create(name="HTML area"))
    SkillRating.objects.create(
        engineer=actors["employee"],
        skill=skill,
        self_level=4,
        validated_level=3,
        target_level=4,
        wants_to_grow=True,
        development_action="Fictional shared troubleshooting plan.",
        assessed_on=timezone.now().date(),
    )
    KpiTarget.objects.create(
        name="HTML level target",
        kpi="fcr",
        scope="engineer",
        engineer=actors["employee"],
        target=70,
        amber=60,
        red=50,
        direction="higher_is_better",
    )
    PromotionEvidence.objects.create(
        engineer=actors["employee"],
        cycle="2026-H2",
        target_level="l2",
        evidence_type="coaching",
        description="Fictional HTML evidence",
    )
    day = timezone.now().date() + timedelta(days=2)
    Certification.objects.create(
        engineer=actors["employee"],
        exam_code="HTML-1",
        title="Fictional HTML certification",
        tier="associate",
        track=CertTrack.objects.create(name="HTML certification track"),
        status="earned",
        renewal_due=day,
        partner_skilling=True,
        exam_retiring=True,
    )
    leave = LeaveRequest.objects.create(
        engineer=actors["employee"], leave_type="annual", start_date=day, end_date=day, working_days=1
    )
    weekly = snapshot(
        [actors["employee"]],
        record_windows(timezone.now(), Repository.team_fact(actors["team"]))["last_week"],
    )[0]
    approved = LeaveRequest.objects.create(
        engineer=actors["peer_profile"],
        leave_type="sick",
        start_date=day,
        end_date=day,
        working_days=1,
        status="approved",
    )
    ScheduleDay.objects.create(
        engineer=actors["peer_profile"],
        date=day,
        availability="sick_leave",
        source="leave_approval",
        leave_request=approved,
    )
    publication = JobRun.objects.create(
        job_code="F8",
        team=actors["team"],
        run_date=day,
        slot="html-fixture",
        status="succeeded",
        summary={"queued": 3, "skipped": 0, "already_queued": 0},
    )
    pages = {
        "engineer": [
            "/my",
            "/my/log",
            "/my/scorecard",
            "/my/leave",
            "/my/skills",
            "/my/growth",
            "/my/settings",
            "/accounts/2fa/",
            "/accounts/sessions/",
            "/team/schedule",
            "/assistant",
            "/directory",
            "/console/config",
            f"/console/config/teams/{actors['team'].pk}",
        ],
        "manager": [
            "/console",
            "/review",
            "/review?tab=leave",
            "/review?view=clean",
            "/review?view=needs",
            "/console/logs",
            "/console/leave",
            "/console/schedule",
            *[f"/console/schedule?view={view}" for view in ("today", "next", "fortnight", "away")],
            f"/console/calendar/cell?engineer={actors['employee'].pk}&date={day}",
            f"/console/calendar/cell?engineer={actors['peer_profile'].pk}&date={day}&origin=planner&view=week",
            f"/analytics/engineer-360?engineer={actors['employee'].pk}",
            "/skills/matrix",
            "/console/promotion",
            "/analytics/overview",
            "/analytics/time",
            "/analytics/cases",
            f"/analytics/cases?date={log.log_date}&weeks=1",
            "/analytics/data-quality",
            "/analytics/schedule",
            "/analytics/skills",
            f"/analytics/schedule?start={day}&end={day}&team={actors['team'].pk}",
            f"/analytics/data-quality?date={log.log_date}&weeks=1",
            "/analytics/certifications",
            "/console/engineers",
            "/console/coaching?new=1",
            "/console/reminders",
            "/console/skill-ratings",
            f"/console/calendar?date={day}&day={day}",
        ],
        "ops": [
            "/console/admin/users",
            "/console/admin/channels",
            "/console/admin/readiness",
            "/console/admin/imports",
            "/console/admin/tokens",
            "/console/admin/jobs/runs",
            f"/console/admin/jobs/runs/{publication.pk}",
            "/console/admin/audit",
            f"/console/engineers/{actors['employee'].pk}",
        ],
        "leadership": [
            "/console/schedule",
            "/console/schedule?view=away",
            "/console/schedule-days",
            f"/analytics/engineer/{actors['employee'].pk}?calendar=analytics",
        ],
        "other": ["/my/leave"],
        "anonymous": ["/accounts/login/"],
    }
    pages["engineer"].append(f"/my/leave?month={day.replace(day=1)}")
    matrix = f"/skills/matrix?engineer={actors['employee'].pk}&skill={skill.pk}"
    pages["manager"].extend([matrix + "&mode=" + mode for mode in ("validated", "self", "gap", "pending")])
    pages["manager"].extend(
        [
            f"/console/leave/{leave.pk}",
            f"/console/leave/{leave.pk}?record_tab=history",
            f"/console/scorecards/{weekly.pk}",
            f"/console/scorecards/{weekly.pk}?record_tab=history",
            "/console/scorecards",
            "/console/quality-scores",
            "/console/config/holidays",
            f"/skills/matrix?engineer={actors['employee'].pk}&skill={skill.pk}&origin=engineer360",
            f"/skills/matrix?engineer={actors['peer_profile'].pk}&skill={skill.pk}",
            f"/console/engineers/{actors['employee'].pk}?tab=profile",
            *[
                f"/console/engineers/{actors['employee'].pk}?tab={tab}"
                for tab in ("summary", "schedule", "scorecards", "skills")
            ],
        ]
    )
    files = []
    for role, urls in pages.items():
        client = Client() if role == "anonymous" else signed_client(actors[role])
        for index, url in enumerate(urls):
            response = client.get(url, secure=True)
            assert response.status_code == 200, (role, url, response.status_code)
            path = tmp_path / f"{role}-{index}.html"
            path.write_bytes(response_body(response))
            files.append(str(path))
    csv_data = (
        "engineer_email,date,availability,planned_hours,notes\n"
        f"{actors['peer_profile'].email},{day},remote,6,Fictional override preview\n"
    )
    imported = signed_client(actors["ops"]).post(
        "/console/admin/imports?kind=schedules",
        {
            "kind": "schedules",
            "file": SimpleUploadedFile("fixture.csv", csv_data.encode(), content_type="text/csv"),
        },
        secure=True,
    )
    assert imported.status_code == 200 and imported.context["leave_overrides"] == 1
    preview_path = tmp_path / "import-preview.html"
    preview_path.write_bytes(response_body(imported))
    files.append(str(preview_path))
    from teamscorecard.notify.services import email_message

    email_message(
        actors["manager"],
        "Fictional HTML notification",
        "Fixture summary",
        "/console",
        manager=True,
        content={
            "team": "Fictional team",
            "sections": [
                {
                    "title": "Scorecards",
                    "headers": ["Engineer", "Utilization"],
                    "rows": [["Fictional <colleague>", "75.0%"]],
                },
                {"title": "Staffing dips", "headers": ["Day"], "rows": [], "empty": "No dips."},
            ],
            "links": [{"label": "Analytics", "path": "/analytics"}],
        },
    )
    email_path = tmp_path / "notification.html"
    email_path.write_text(mail.outbox[-1].alternatives[0].content, encoding="utf-8")
    files.append(str(email_path))
    result = subprocess.run(
        [
            java,
            "-Dfile.encoding=UTF-8",
            "-cp",
            classpath,
            "nu.validator.client.SimpleCommandLineValidator",
            "--errors-only",
            "--format",
            "json",
            *files,
        ],
        capture_output=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )
    evidence = {
        "tool": "Nu HTML Checker",
        "pages": sum(map(len, pages.values())),
        "email_documents": 1,
        "status": "passed" if result.returncode == 0 else "failed",
        "diagnostics": result.stderr,
        "stdout": result.stdout,
    }
    Path("artifacts").mkdir(exist_ok=True)
    Path("artifacts/html-validation.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    assert result.returncode == 0, result.stderr + result.stdout
