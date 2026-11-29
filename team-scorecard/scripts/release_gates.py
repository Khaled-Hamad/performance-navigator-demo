"""Fail closed when required external acceptance tools or evidence are absent."""

import hashlib
import json
import os
import re
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

if __package__:
    from scripts.pitr_drill import validate_report
else:
    from pitr_drill import validate_report


def run(command):
    subprocess.run(command, check=True)


def record_success(data):
    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "teamscorecard.core.settings")
    django.setup()
    from teamscorecard.core.models import AppSetting

    AppSetting.objects.update_or_create(
        key="release_ci_verified",
        defaults={
            "value": {
                "status": "passed",
                "images": data["images"],
                "verified_at": datetime.now(UTC).isoformat(),
            }
        },
    )


def evidence(path, images):
    root = Path(path).resolve().parent
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data["image"] != images["TSC_IMAGE"] or data["images"] != images:
        raise ValueError("Acceptance evidence belongs to different app/database/proxy images.")
    at = datetime.fromisoformat(data["created_at"])
    if at.tzinfo is None or not datetime.now(UTC) - timedelta(hours=24) <= at <= datetime.now(
        UTC
    ) + timedelta(minutes=5):
        raise ValueError("Acceptance evidence must be timezone-aware and no older than 24 hours.")
    for key in ("accessibility", "nu_html", "performance", "first_live_week", "wal_restore"):
        row = data["checks"][key]
        artifact = (root / row["artifact"]).resolve()
        if row["status"] != "passed" or not artifact.is_relative_to(root) or not artifact.is_file():
            raise ValueError(f"{key}: successful, local evidence is required.")
        if hashlib.sha256(artifact.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError(f"{key}: artifact digest mismatch.")
        if key == "wal_restore":
            validate_report(json.loads(artifact.read_text(encoding="utf-8")), images)
    return data


def main():
    required = ["docker", "gitleaks", "trivy", "firefox", "geckodriver", "java", "zap-baseline.py"]
    missing = [name for name in required if shutil.which(name) is None]
    if missing:
        raise SystemExit("Release blocked: missing tools: " + ", ".join(missing))
    target = os.environ.get("ACCEPTANCE_BASE_URL")
    images = {key: os.environ.get(key, "") for key in ("TSC_IMAGE", "TSC_POSTGRES_IMAGE", "CADDY_IMAGE")}
    validator = os.environ.get("NU_VALIDATOR_CLASSPATH") or os.environ.get("NU_VALIDATOR_JAR")
    if (
        not target
        or not target.startswith("https://")
        or any(not re.fullmatch(r"[^@\s]+@sha256:[0-9a-f]{64}", value) for value in images.values())
        or not validator
    ):
        raise SystemExit(
            "Release blocked: HTTPS ACCEPTANCE_BASE_URL, digest-pinned app/database/Caddy images and NU_VALIDATOR_CLASSPATH are required."
        )
    os.environ.setdefault("NU_VALIDATOR_CLASSPATH", validator)
    os.environ.setdefault("JAVA_BINARY", shutil.which("java") or "")
    run(["docker", "compose", "config", "--quiet"])
    run(["gitleaks", "dir", ".", "--redact", "--no-banner"])
    trivy = [
        "--db-repository",
        "public.ecr.aws/aquasecurity/trivy-db:2",
        "--exit-code",
        "1",
        "--severity",
        "HIGH,CRITICAL",
    ]
    run(["trivy", "fs", *trivy, "."])
    for value in images.values():
        run(["trivy", "image", *trivy, value])
    context = os.environ.get("ZAP_AUTH_CONTEXT")
    if not context:
        raise SystemExit("Release blocked: supply an authenticated ZAP_AUTH_CONTEXT.")
    run(["zap-baseline.py", "-t", target, "-n", context, "-r", "artifacts/zap.html"])
    run(
        [
            "uv",
            "run",
            "--frozen",
            "pytest",
            "--strict-markers",
            "-m",
            "not load",
            "--cov=teamscorecard",
            "--cov-report=json:artifacts/coverage.json",
            "--junitxml=artifacts/pytest.xml",
        ]
    )
    run(["uv", "run", "--frozen", "python", "scripts/check_coverage.py"])
    run(["uv", "run", "--frozen", "python", "-m", "scripts.check_acceptance_inventory"])
    run(["uv", "run", "--frozen", "pytest", "--strict-markers", "-m", "load"])
    run(["uv", "run", "--frozen", "python", "scripts/pitr_drill.py"])
    try:
        accepted = evidence("artifacts/release-evidence.json", images)
    except (OSError, KeyError, ValueError) as error:
        raise SystemExit(f"Release blocked: {error}. See docs/GO-LIVE.md.") from error
    record_success(accepted)
    print("Release gates passed for the specified image and acceptance evidence.")


if __name__ == "__main__":
    main()
