import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_prescribed_make_interfaces_exist_and_upgrade_is_gated():
    make = (ROOT / "Makefile").read_text(encoding="utf-8")
    targets = set(re.findall(r"^([a-z][a-z-]*):", make, re.MULTILINE))
    prescribed = {
        "dev",
        "test",
        "lint",
        "ci",
        "verify-vendor",
        "build",
        "deploy",
        "bootstrap",
        "sample-data",
        "remove-sample-data",
        "backup",
        "restore-drill",
        "upgrade",
        "sbom",
    }
    assert prescribed <= targets
    upgrade = make.split("\nupgrade:", 1)[1].split("\n\n", 1)[0]
    assert upgrade.index("$(MAKE) ci") < upgrade.index("$(MAKE) deploy")
    assert "tsc_remove_sample_data" in make and "tsc_bootstrap --sample-data" in make
    assert "BACKUP_COMPOSE_FILE" in make and "deploy/compose.s3.yaml" in make


def test_development_stack_reloads_current_source_without_weakening_production():
    dev = yaml.safe_load((ROOT / "compose.dev.yaml").read_text(encoding="utf-8"))["services"]
    assert "--reload" in dev["web"]["command"]
    for service in ("web", "worker"):
        assert dev[service]["environment"]["APP_ENV"] == "development"
        assert "./src:/app/src:ro" in dev[service]["volumes"]
    assert dev["mailpit"]["ports"] == ["127.0.0.1:8025:8025"]
    production = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
    assert "--reload" not in production["services"]["web"].get("command", [])
    assert production["services"]["migrate"]["command"] == [
        "python",
        "manage.py",
        "tsc_bootstrap",
        "--update",
    ]
