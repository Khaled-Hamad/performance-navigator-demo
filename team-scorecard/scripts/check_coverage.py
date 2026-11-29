"""Enforce SPEC 17 coverage bars without hiding low-coverage modules."""

import json
import sys
from pathlib import Path


def failures(report):
    results = []
    summary = report["totals"]
    if summary["percent_covered"] < 85:
        results.append(f"Overall branch-inclusive coverage {summary['percent_covered']:.2f}% < 85%.")
    for path, data in report["files"].items():
        normalized = path.replace("\\", "/")
        if "/rules/" in normalized and not normalized.endswith("/repository.py"):
            if data["missing_lines"] or data["missing_branches"]:
                results.append(f"{normalized}: pure rules require 100% statement/branch coverage.")
        if normalized.endswith("/services.py"):
            stats = data["summary"]
            percentage = 100 * stats["covered_lines"] / max(1, stats["num_statements"])
            if percentage < 90:
                results.append(f"{normalized}: service line coverage {percentage:.2f}% < 90%.")
    return results


if __name__ == "__main__":
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "artifacts/coverage.json")
    if not path.is_file():
        raise SystemExit("Coverage evidence is missing; run the complete instrumented acceptance suite.")
    errors = failures(json.loads(path.read_text(encoding="utf-8")))
    if errors:
        raise SystemExit("\n".join(errors))
    print("All required coverage bars passed.")
