import hashlib
from configparser import ConfigParser
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("path", sorted((ROOT / "deploy").rglob("*.sh")), ids=lambda path: path.name)
def test_shipped_shell_scripts_have_posix_line_endings(path):
    content = path.read_bytes()
    assert content.startswith(b"#!/bin/sh\n"), f"{path.name}: POSIX shebang must end with LF."
    assert b"\r" not in content, f"{path.name}: carriage returns break Linux shell execution."
    assert content.endswith(b"\n")


def test_postgres_image_removes_unused_root_privilege_helper():
    recipe = (ROOT / "deploy" / "Dockerfile.postgres").read_text(encoding="utf-8")
    assert "rm -f /usr/local/bin/gosu" in recipe
    assert recipe.rindex("USER postgres") > recipe.index("rm -f /usr/local/bin/gosu")


def test_alpine_backup_build_binds_latest_offline_source_and_excludes_build_tools():
    recipe = (ROOT / "deploy" / "Dockerfile.alpine").read_text(encoding="utf-8")
    checksum = "7409309d5b69365ecc21f3f9c377056a6a4cdc327ce062e41354a442989d22d0"
    source = ROOT / "ci" / "pgbackrest-2.60.0.tar.gz"
    assert hashlib.sha256(source.read_bytes()).hexdigest() == checksum
    assert checksum in recipe and "sha256sum -c -" in recipe
    assert "COPY ci/pgbackrest-2.60.0.tar.gz" in recipe and "github.com" not in recipe
    builder, runtime = recipe.split("FROM ${POSTGRES_IMAGE}", 2)[1:]
    assert "build-base meson ninja pkgconf py3-yaml" in builder
    assert "COPY --from=backup-build" in runtime and "/tmp/source/LICENSE" in runtime
    assert "build-base" not in runtime and "py3-yaml" not in runtime and "-dev" not in runtime
    assert "rm -f /usr/local/bin/gosu" in runtime and "USER postgres" in runtime
    assert "HEALTHCHECK" in runtime
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "build-database-alpine:" in makefile and "--file deploy/Dockerfile.alpine" in makefile


def test_backup_configuration_is_encrypted_retained_and_fail_closed():
    config = ConfigParser()
    config.read(ROOT / "deploy" / "pgbackrest.conf.example")
    global_config = config["global"]
    assert global_config["repo1-cipher-type"] == global_config["repo2-cipher-type"] == "aes-256-cbc"
    assert global_config["repo1-retention-full"] == "35"
    assert global_config["repo1-retention-full-type"] == "time"
    assert global_config["repo2-retention-full"] == "12"
    assert global_config["repo2-retention-full-type"] == "count"
    assert global_config["archive-async"] == "n" and global_config["archive-check"] == "y"
    assert "archive-push-queue-max" not in global_config
    assert "repo1-cipher-pass" not in global_config and "repo2-cipher-pass" not in global_config


def test_native_s3_repositories_are_encrypted_tls_verified_and_have_no_bundled_credentials():
    config = ConfigParser()
    config.read(ROOT / "deploy" / "pgbackrest.s3.conf.example")
    settings = config["global"]
    for number in (1, 2):
        prefix = f"repo{number}-"
        assert settings[prefix + "type"] == "s3"
        assert settings[prefix + "cipher-type"] == "aes-256-cbc"
        assert settings[prefix + "storage-verify-tls"] == "y"
        assert settings[prefix + "s3-key-type"] == "shared"
        for field in ("s3-key", "s3-key-secret", "s3-bucket", "s3-endpoint", "s3-region"):
            assert settings[prefix + field] == ""
    assert settings["repo1-path"] != settings["repo2-path"]
    assert settings["repo1-retention-full-type"] == "time" and settings["repo1-retention-full"] == "35"
    assert settings["repo2-retention-full-type"] == "count" and settings["repo2-retention-full"] == "12"
    assert settings["archive-async"] == "n" and settings["archive-copy"] == "y"
    assert "repo1-cipher-pass" not in settings and "repo2-cipher-pass" not in settings
    overlay = yaml.safe_load((ROOT / "deploy" / "compose.s3.yaml").read_text(encoding="utf-8"))
    for name in ("db", "physical-backup"):
        service = overlay["services"][name]
        assert service["networks"] == ["app", "backup-egress"]
        assert "ports" not in service and "volumes" not in service
    assert overlay["networks"]["backup-egress"].get("internal") is not True
    base = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
    assert "backup-egress" not in base["services"]["web"]["networks"]
    assert not any(
        "/var/lib/pgbackrest/" in volume
        for name in ("db", "physical-backup")
        for volume in base["services"][name]["volumes"]
    )
    posix = yaml.safe_load((ROOT / "deploy" / "compose.posix.yaml").read_text(encoding="utf-8"))
    for name in ("db", "physical-backup"):
        assert len(posix["services"][name]["volumes"]) == 2
        assert all("BACKUP_" in value for value in posix["services"][name]["volumes"])
    wrapper = (ROOT / "deploy" / "pgbackrest-command.sh").read_text(encoding="utf-8")
    assert "/proc/self/mountinfo" in wrapper and "posix|s3" in wrapper
    assert "--repo1-storage-verify-tls" in wrapper and "--repo2-storage-verify-tls" in wrapper


def test_compose_wires_wal_backups_and_separates_privileged_credentials():
    compose = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
    services = compose["services"]
    database, agent, web = services["db"], services["physical-backup"], services["web"]
    assert "archive_mode=on" in database["command"] and "archive_timeout=300" in database["command"]
    assert (
        "archive_command=/usr/local/bin/tsc-pgbackrest --stanza=teamscorecard archive-push %p"
        in database["command"]
    )
    assert all(value.startswith("${TSC_POSTGRES_IMAGE:?") for value in (agent["image"], database["image"]))
    assert agent["user"] == "postgres"
    assert "postgres:/var/lib/postgresql/data:ro" in agent["volumes"]
    assert agent["networks"] == ["app"] and "ports" not in agent
    assert web["depends_on"]["physical-backup"]["condition"] == "service_healthy"
    assert "APP_ENV_FILE" in web["env_file"] and web["env_file"] != ".env"
    assert not any("pgbackrest" in volume for volume in web["volumes"])
    runtime = (ROOT / ".env.runtime.example").read_text(encoding="utf-8")
    assert "DATABASE_OWNER_PASSWORD=" not in runtime and "POSTGRES_ADMIN_PASSWORD=" not in runtime
    assert "MIGRATION_DATABASE_URL=" not in runtime
    wrapper = (ROOT / "deploy" / "pgbackrest-command.sh").read_text(encoding="utf-8")
    assert "archive-push-queue-max" in wrapper and "archive-queue-max" in wrapper
    assert "--repo1-cipher-type=aes-256-cbc" in wrapper and "--repo2-cipher-type=aes-256-cbc" in wrapper
    assert "--no-archive-async" in wrapper


def test_pitr_configuration_cannot_mount_production_volume_or_rearchive():
    compose = yaml.safe_load((ROOT / "deploy" / "compose.restore.yaml").read_text(encoding="utf-8"))
    assert compose["name"] == "teamscorecard-restore-drill"
    restore, recovered = compose["services"]["restore"], compose["services"]["recovered-db"]
    assert restore["network_mode"] == recovered["network_mode"] == "none"
    assert "ports" not in recovered and "archive_mode=off" in recovered["command"]
    assert "restore" in restore["command"] and "--delta" not in restore["command"]
    assert "--target-action=pause" in restore["command"]
    assert any("RESTORE_TARGET" in argument for argument in restore["command"])
    assert "restored-postgres:/var/lib/postgresql/data" in restore["volumes"]
    assert "postgres:/var/lib/postgresql/data" not in restore["volumes"]
    assert any("PGBACKREST_RESTORE_CONFIG" in volume for volume in restore["volumes"])
    posix = yaml.safe_load((ROOT / "deploy" / "compose.restore.posix.yaml").read_text(encoding="utf-8"))
    repositories = posix["services"]["restore"]["volumes"]
    assert len(repositories) == 2 and all(volume.endswith(":ro") for volume in repositories)


def test_s3_restore_egress_is_separate_from_production_and_uses_read_only_configuration():
    class ResetLoader(yaml.SafeLoader):
        pass

    ResetLoader.add_constructor("!reset", lambda loader, node: None)
    restore = yaml.load(
        (ROOT / "deploy" / "compose.restore.s3.yaml").read_text(encoding="utf-8"), Loader=ResetLoader
    )
    assert set(restore["networks"]) == {"restore-egress"}
    for name in ("restore", "recovered-db"):
        service = restore["services"][name]
        assert service["network_mode"] is None and service["networks"] == ["restore-egress"]
        assert "ports" not in service and "volumes" not in service
