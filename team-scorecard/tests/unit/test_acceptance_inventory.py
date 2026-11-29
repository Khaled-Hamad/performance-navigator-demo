import json
from pathlib import Path

import pytest

from scripts.check_acceptance_inventory import (
    JOB_SCENARIOS,
    compile_inventory,
    require_job_scenarios,
    validate_permission_check,
)
from tests.acceptance import source_digest


def test_acceptance_requires_each_job_state_not_just_one_row_per_job():
    nodes = {
        f"tests/jobs/test_calendar_acceptance.py::{function}[{calendar}{'-' + variant if variant else ''}]"
        for function, variants in JOB_SCENARIOS.items()
        for calendar in ("Cairo", "Dublin", "Custom")
        for variant in variants
    }
    nodes.add(
        "tests/jobs/test_calendar_acceptance.py::"
        "test_f5_executed_job_matches_every_closed_golden_engineer_week"
    )
    require_job_scenarios(nodes)
    nodes.remove(
        "tests/jobs/test_calendar_acceptance.py::"
        "test_f7_full_lifecycle_and_working_day_controls[Custom-reject]"
    )
    with pytest.raises(ValueError, match="Custom-reject"):
        require_job_scenarios(nodes)


@pytest.mark.parametrize(
    "row",
    [
        {"expected": 200, "actual": 403},
        {"control": "csrf-valid", "expected": "view reached without CSRF rejection", "actual": 200},
        {
            "control": "csrf-valid",
            "expected": "view reached without CSRF rejection",
            "actual": 403,
            "csrf_rejected": True,
        },
    ],
)
def test_acceptance_rejects_incorrect_or_unproven_permission_check(row):
    with pytest.raises(ValueError, match="Permission expectation"):
        validate_permission_check(row, "fixture")


def test_acceptance_distinguishes_view_denial_from_csrf_denial():
    validate_permission_check(
        {
            "control": "csrf-valid",
            "expected": "view reached without CSRF rejection",
            "actual": 403,
            "csrf_rejected": False,
        },
        "fixture",
    )
    validate_permission_check({"expected": 403, "actual": 403}, "fixture")


def test_acceptance_rejects_failed_full_run(tmp_path):
    report = tmp_path / "pytest.xml"
    report.write_text(
        '<testsuites><testsuite><testcase classname="tests.example" name="bad">'
        "<failure/></testcase></testsuite></testsuites>"
    )
    with pytest.raises(ValueError, match="contains failures"):
        compile_inventory(tmp_path, report)


def test_acceptance_rejects_skipped_full_run(tmp_path):
    report = tmp_path / "pytest.xml"
    report.write_text(
        '<testsuites><testsuite><testcase classname="tests.example" name="missing-tool">'
        "<skipped/></testcase></testsuite></testsuites>"
    )
    with pytest.raises(ValueError, match="contains skipped tests"):
        compile_inventory(tmp_path, report)


@pytest.mark.parametrize("control", ("stale", "missing-current-test", "empty", "missing-role"))
def test_acceptance_rejects_stale_empty_or_uncovered_inventory(tmp_path, control):
    report = tmp_path / "pytest.xml"
    report.write_text(
        '<testsuites><testsuite><testcase classname="tests.example" name="good"/></testsuite></testsuites>'
    )
    for kind in ("permission", "job"):
        directory = tmp_path / f"{kind}-inventory"
        directory.mkdir()
        data = {
            "test": "tests/example.py::good",
            "source_sha256": "stale" if control == "stale" else source_digest(),
            "routes": ["healthz"],
            "resources": ["teams"],
            "checks": [] if control == "empty" else [{"expected": 200, "actual": 200}],
        }
        if control == "missing-current-test":
            data["test"] = "tests/example.py::missing"
        (directory / "fixture.json").write_text(json.dumps(data))
    message = {
        "stale": "Stale source",
        "missing-current-test": "no successful",
        "empty": "Empty acceptance",
        "missing-role": "Missing finite role",
    }[control]
    with pytest.raises(ValueError, match=message):
        compile_inventory(Path(tmp_path), report)
