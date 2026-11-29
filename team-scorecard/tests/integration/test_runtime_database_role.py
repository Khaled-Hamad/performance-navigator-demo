import uuid
from datetime import date

import pytest
from django.db import ProgrammingError, connection, transaction
from psycopg import sql

from teamscorecard.daylog.models import DailyLog, TimeEntry
from teamscorecard.daylog.services import review_day
from teamscorecard.jobs.models import JobRun
from teamscorecard.jobs.tasks import execute, run_job
from teamscorecard.rules import ENGINE_VERSION
from teamscorecard.rules.repository import Repository
from teamscorecard.scorecards.services import snapshot

pytestmark = pytest.mark.django_db(transaction=True)


def test_nonowner_runtime_can_write_audited_records_compute_snapshot_and_enqueue_without_ddl(actors):
    role = sql.Identifier("tsc_runtime_probe_" + uuid.uuid4().hex)
    with connection.cursor() as cursor:
        cursor.execute("SELECT rolcreaterole OR rolsuper FROM pg_roles WHERE rolname=current_user")
        assert cursor.fetchone()[0], "Use a disposable role-capable PostgreSQL validation account."
        cursor.execute(
            sql.SQL("CREATE ROLE {} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT").format(role)
        )
    job_id = None
    try:
        with connection.cursor() as cursor:
            for grant in (
                "GRANT USAGE ON SCHEMA public TO {}",
                "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}",
                "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}",
                "GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO {}",
            ):
                cursor.execute(sql.SQL(grant).format(role))
            cursor.execute(sql.SQL("SET ROLE {}").format(role))
            cursor.execute(
                "SELECT rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname=current_user"
            )
            assert cursor.fetchone() == (False, False, False)
            cursor.execute(
                "SELECT pg_get_userbyid(relowner) <> current_user FROM pg_class WHERE oid=%s::regclass",
                [DailyLog._meta.db_table],
            )
            assert cursor.fetchone()[0]
        with pytest.raises(ProgrammingError) as denied, transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("CREATE TABLE public.tsc_forbidden_runtime_probe (id integer)")
            transaction.set_rollback(True)
        assert denied.value.__cause__.sqlstate == "42501"
        row = DailyLog.objects.create(
            engineer=actors["employee"],
            log_date=date(2026, 10, 28),
            status="submitted",
            planned_hours=8,
            total_hours=4,
            productive_hours=4,
            new_cases=1,
            cases_worked=1,
            cases_resolved=1,
            fcr_cases=1,
        )
        entry = TimeEntry.objects.create(
            engineer=row.engineer,
            daily_log=row,
            entry_date=row.log_date,
            category=actors["category"],
            hours=4,
            case_number="2610290040005678",
        )
        entry.refresh_from_db(fields=["entry_no"])
        assert entry.entry_no and row.events.exists()
        review_day(actors["manager"], row.pk, "approve", row.version, "Fictional independent review.")
        row.refresh_from_db()
        assert row.status == "approved"
        score = Repository([row.engineer], date(2026, 10, 25), date(2026, 10, 31)).score(row.engineer_id)
        assert score.values["cases_resolved"] == 1
        card = snapshot([row.engineer], date(2026, 10, 25))[0]
        assert card.engine_version == ENGINE_VERSION and card.cases_resolved == 1
        run = JobRun.objects.create(
            job_code="F5",
            team=row.engineer.team,
            run_date=date(2026, 10, 25),
            slot="runtime-role-probe",
        )
        job_id = execute.defer(run_id=str(run.pk))
        assert job_id
        run_job(str(run.pk))
        run.refresh_from_db()
        assert run.status == "succeeded" and run.summary["snapshots"] == 3
        with connection.cursor() as cursor:
            cursor.execute("SELECT id FROM procrastinate_jobs WHERE id=%s", [job_id])
            assert cursor.fetchone() == (job_id,)
            cursor.execute("DELETE FROM procrastinate_jobs WHERE id=%s", [job_id])
    finally:
        with connection.cursor() as cursor:
            cursor.execute("RESET ROLE")
            if job_id is not None:
                cursor.execute("DELETE FROM procrastinate_jobs WHERE id=%s", [job_id])
            for revoke in (
                "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {}",
                "REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {}",
                "REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM {}",
                "REVOKE ALL ON SCHEMA public FROM {}",
            ):
                cursor.execute(sql.SQL(revoke).format(role))
            cursor.execute(sql.SQL("DROP ROLE {}").format(role))
