"""Verify current-source, successful-test-backed finite acceptance inventories."""

import json
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

from tests.acceptance import source_digest

ROLES = ("engineer", "manager", "ops", "leadership", "plain", "anonymous")
REQUIRED_ROLE_TESTS = {
    "test_discovered_surfaces": (
        "test_recursive_page_partial_export_and_api_inventory",
        "test_resource_alias_tab_and_export_inventory",
        "test_all_native_list_status_tabs_modes_and_exports",
        "test_bearer_api_scope_and_cookie_independence",
    ),
    "test_action_inventory": (
        "test_each_log_and_leave_action_in_every_status_role_and_scope",
        "test_log_edit_preview_and_personal_save_every_state_and_scope",
        "test_all_evidence_alias_decisions_and_skill_validation_aliases",
        "test_crafted_personal_post_cannot_write_someone_else_or_review_own_data",
        "test_sensitive_actions_reject_wrong_roles_and_stale_reauthentication",
        "test_denied_writes_cover_every_resource_slug_and_alias",
        "test_all_bulk_actions_status_stale_self_and_team_boundaries",
        "test_planner_actions_and_every_cell_and_skill_editor_origin",
        "test_account_owned_actions_ignore_crafted_other_account_and_snapshot_ids",
        "test_private_leave_and_coaching_projections_across_every_record_alias",
    ),
}
CALENDARS = {"sun_thu": "Africa/Cairo", "mon_fri": "Europe/Dublin", "custom": "Europe/Dublin"}
JOB_SCENARIOS = {
    "test_f1_time_link_schedule_holiday_and_repeated_worker_controls": ("",),
    "test_f2_reminder_window_submission_omission_and_email_fallback": ("",),
    "test_f2_each_configured_channel_and_successful_delivery_is_idempotent": (
        "email",
        "push",
        "push_email",
    ),
    "test_f3_exact_threshold_single_manager_email_and_advisor_cc": ("2", "3"),
    "test_f4_last_working_day_and_idempotent_weekly_message": ("",),
    "test_f5_first_working_day_updates_not_duplicates": ("",),
    "test_f6_snapshot_dependency_and_noon_missing_fallback": ("True", "False"),
    "test_f7_full_lifecycle_and_working_day_controls": (
        "approve",
        "reject",
        "cancel",
        "training",
        "expired",
        "no-approver",
    ),
    "test_f8_requested_week_one_message_per_linked_engineer": ("",),
    "test_f9_all_quarter_months_and_manager_window": ("",),
    "test_f10_each_multiweek_rule_and_no_matching_email": ("low", "high", "backlog", "compliance", "none"),
    "test_two_tick_workers_and_two_f1_workers_use_one_slot_and_one_draft": ("",),
    "test_two_independent_leave_reviewers_have_one_winner": ("",),
    "test_failure_email_links_to_an_existing_restricted_run_view": ("",),
    "test_every_job_executes_from_the_real_postgresql_queue": ("",),
    "test_actual_queue_retries_smtp_then_falls_back_without_duplicate_push": ("",),
}


def require_job_scenarios(collected):
    for function, variants in JOB_SCENARIOS.items():
        for calendar in ("Cairo", "Dublin", "Custom"):
            for variant in variants:
                suffix = calendar + ("-" + variant if variant else "")
                node = f"tests/jobs/test_calendar_acceptance.py::{function}[{suffix}]"
                if node not in collected:
                    raise ValueError(f"Missing finite job scenario: {node}")
    golden = (
        "tests/jobs/test_calendar_acceptance.py::"
        "test_f5_executed_job_matches_every_closed_golden_engineer_week"
    )
    if golden not in collected:
        raise ValueError("Missing executed-job golden reference.")


def validate_permission_check(row, node):
    expected = row.get("expected")
    if expected == "view reached without CSRF rejection":
        valid = row.get("control") == "csrf-valid" and row.get("csrf_rejected") is False
    else:
        valid = expected is None or expected == row["actual"]
    if not valid:
        raise ValueError(f"Permission expectation mismatch or unproven control: {node}")


def compile_inventory(root, junit):
    tree = ElementTree.parse(junit)
    successful = set()
    for case in tree.iter("testcase"):
        if any(case.find(tag) is not None for tag in ("failure", "error")):
            raise ValueError("The current full test report contains failures.")
        if case.find("skipped") is not None:
            raise ValueError("The current full test report contains skipped tests.")
        successful.add(case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"])
    digest = source_digest()
    collected = {}
    routes = resources = None
    permission_rows, job_rows = [], []
    for kind in ("permission", "job"):
        paths = sorted((root / f"{kind}-inventory").glob("*.json"))
        if not paths:
            raise ValueError(f"Missing {kind} inventory.")
        for path in paths:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data["source_sha256"] != digest:
                raise ValueError(f"Stale source inventory: {path.name}")
            node = data["test"]
            if node not in successful:
                raise ValueError(f"Inventory has no successful current full-run test: {node}")
            rows = data["checks"]
            if not rows:
                raise ValueError(f"Empty acceptance inventory: {node}")
            collected[node] = {
                "file": str(Path(f"{kind}-inventory") / path.name),
                "checks": len(rows),
            }
            if kind == "permission":
                if routes is None:
                    routes, resources = data["routes"], data["resources"]
                if (routes, resources) != (data["routes"], data["resources"]):
                    raise ValueError("URL/resource discovery changed during acceptance.")
                for row in rows:
                    validate_permission_check(row, node)
                permission_rows.extend(rows)
            else:
                job_rows.extend(rows)
    for module, functions in REQUIRED_ROLE_TESTS.items():
        for function in functions:
            for role in ROLES:
                node = f"tests/permissions/{module}.py::{function}[{role}]"
                if node not in collected:
                    raise ValueError(f"Missing finite role/action coverage: {node}")
    require_job_scenarios(collected)
    csrf = (
        "tests/permissions/test_discovered_surfaces.py::"
        "test_every_unsafe_leaf_and_resource_alias_requires_csrf"
    )
    if csrf not in collected:
        raise ValueError("Missing complete discovered unsafe-route CSRF controls.")
    reference_tests = {
        "tests/permissions/test_url_matrix.py::"
        "test_ops_reference_alias_updates_are_versioned_audited_and_reject_stale_writes": 3,
        "tests/permissions/test_url_matrix.py::"
        "test_authorized_personal_alias_updates_preserve_scope_and_optimistic_lock": 5,
        "tests/permissions/test_url_matrix.py::"
        "test_scorecard_alias_recompute_requires_ops_and_fresh_authentication": 3,
        "tests/e2e/test_firefox_workflows.py::test_keyboard_skip_navigation_forms_and_rendered_theme_contrast": 2,
        "tests/e2e/test_firefox_workflows.py::test_invitation_real_totp_enrollment_and_assistant": 1,
        "tests/e2e/test_firefox_workflows.py::test_real_mfa_dynamic_split_review_and_mobile": 1,
        "tests/e2e/test_firefox_workflows.py::test_leave_publish_quality_skills_career_and_scoping": 1,
        "tests/e2e/test_firefox_workflows.py::test_authenticated_zap_passive_baseline": 1,
        "tests/e2e/test_html_validation.py::test_actual_rendered_key_pages_with_nu_validator": 1,
    }
    references = {}
    for prefix, count in reference_tests.items():
        nodes = sorted(node for node in successful if node == prefix or node.startswith(prefix + "["))
        if len(nodes) != count:
            raise ValueError(f"Missing successful alias/browser/HTML acceptance references: {prefix}")
        references[prefix] = nodes
    for calendar, zone in CALENDARS.items():
        for job in (f"F{number}" for number in range(1, 11)):
            if not any(
                row.get("calendar") == calendar and row.get("zone") == zone and row.get("job") == job
                for row in job_rows
            ):
                raise ValueError(f"Missing calendar/job combination: {calendar}/{job}")
        for channel in ("email", "push", "push_email"):
            if not any(
                row.get("calendar") == calendar and row.get("job") == "F2" and row.get("channel") == channel
                for row in job_rows
            ):
                raise ValueError(f"Missing configured transport: {calendar}/{channel}")
    for role in ROLES:
        for scope in ("own", "same", "other"):
            if not any(row.get("role") == role and row.get("scope") == scope for row in permission_rows):
                raise ValueError(f"Missing permission scope: {role}/{scope}")
    return {
        "source_sha256": digest,
        "url_leaf_count": len(routes),
        "url_leaves": routes,
        "resource_slugs": resources,
        "roles": list(ROLES),
        "scopes": ["own", "same", "other"],
        "permission_checks": len(permission_rows),
        "permission_methods": dict(Counter(row.get("method", "GET") for row in permission_rows)),
        "permission_controls": dict(
            Counter(row.get("variant", row.get("control", "unspecified")) for row in permission_rows)
        ),
        "job_checks": len(job_rows),
        "job_calendar_combinations": {
            f"{calendar}/{job}": sum(
                row.get("calendar") == calendar and row.get("job") == job for row in job_rows
            )
            for calendar in CALENDARS
            for job in (f"F{number}" for number in range(1, 11))
        },
        "tests": collected,
        "authorized_alias_and_browser_references": references,
        "scope_applicability": {
            "global_references": "Not engineer-object-scoped; every role is checked.",
            "unlinked_own_engineer": "Not applicable; missing-profile behavior is checked explicitly.",
            "account_owned_actions": "Account ownership remains applicable without an engineer profile.",
            "private_own_identity": "SPEC 4.4.2 permits the engineer's own reason; peers remain masked.",
        },
        "finite_job_scenarios": JOB_SCENARIOS,
        "method_applicability": {
            "pages_and_partials": "GET plus POST where declared; mutation payload/state controls are listed per test.",
            "api": "Read-only bearer scorecard API; no PUT/PATCH/DELETE operation is declared.",
            "csrf": "Every discovered POST/PUT/PATCH/DELETE handler and every resource alias, missing/invalid/valid tokens.",
            "undeclared_methods": "Not application actions; method-rejection behavior is not claimed as a CRUD implementation.",
        },
        "full_run_successful_tests": len(successful),
        "excluded": [
            "Independent assistive-technology/manual accessibility and ASVS/privacy review",
            "Linux/OCI build/runtime/image evidence and physical WAL/PITR replay",
            "Live domain, SMTP inbox, Web Push devices/providers and pilot",
        ],
    }


if __name__ == "__main__":
    import hashlib

    root = Path("artifacts")
    report = root / "pytest.xml"
    result = compile_inventory(root, report)
    result["full_run_report_sha256"] = hashlib.sha256(report.read_bytes()).hexdigest()
    (root / "acceptance-inventory.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                key: result[key]
                for key in (
                    "source_sha256",
                    "url_leaf_count",
                    "permission_checks",
                    "job_checks",
                    "full_run_successful_tests",
                )
            }
        )
    )
