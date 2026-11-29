import hashlib
import json
from datetime import UTC, datetime

import pytest

from scripts.release_gates import evidence
from tests.unit.test_pitr_evidence import report


def test_release_evidence_binds_database_and_proxy_as_well_as_app(tmp_path):
    images = {
        "TSC_IMAGE": "registry/app@sha256:" + "a" * 64,
        "TSC_POSTGRES_IMAGE": "registry/database@sha256:" + "b" * 64,
        "CADDY_IMAGE": "registry/proxy@sha256:" + "c" * 64,
    }
    artifact = tmp_path / "check.json"
    physical = report()
    physical["images"] = images
    artifact.write_text(json.dumps(physical), encoding="utf-8")
    data = {
        "image": images["TSC_IMAGE"],
        "images": images,
        "created_at": datetime.now(UTC).isoformat(),
        "checks": {
            name: {
                "status": "passed",
                "artifact": artifact.name,
                "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
            }
            for name in ("accessibility", "nu_html", "performance", "first_live_week", "wal_restore")
        },
    }
    path = tmp_path / "release.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert evidence(path, images) == data
    with pytest.raises(ValueError, match="different"):
        evidence(path, {**images, "TSC_POSTGRES_IMAGE": "other-database"})
    with pytest.raises(ValueError, match="different"):
        evidence(path, {**images, "CADDY_IMAGE": "other-proxy"})
    artifact.write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="digest mismatch"):
        evidence(path, images)
