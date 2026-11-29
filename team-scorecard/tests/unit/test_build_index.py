import hashlib
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("index", ("https://pypi.org/simple/", "https://pypi.tuna.tsinghua.edu.cn/simple/"))
def test_build_index_accepts_only_supported_public_https_indexes(index):
    result = subprocess.run(
        [sys.executable, str(ROOT / "ci" / "validate_build_index.py"), index],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "index",
    (
        "http://pypi.org/simple/",
        "https://fixture@pypi.org/simple/",
        "https://pypi.org/simple/?query=1",
        "https://pypi.org/simple/#fragment",
        "https://example.com/simple/",
        "",
    ),
)
def test_build_index_rejects_http_credentials_queries_and_unapproved_hosts(index):
    result = subprocess.run(
        [sys.executable, str(ROOT / "ci" / "validate_build_index.py"), index],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "supported public HTTPS package index" in result.stderr


@pytest.fixture
def digest_workspace(tmp_path, monkeypatch):
    from tests import acceptance

    inputs = (
        "SPEC.md",
        "AGENTS.md",
        "pyproject.toml",
        "uv.lock",
        "Makefile",
        "compose.yaml",
        "compose.dev.yaml",
        "Caddyfile",
        "Dockerfile",
        ".semgrep.yml",
        ".gitleaks.toml",
        "manage.py",
        ".dockerignore",
    )
    for name in inputs:
        (tmp_path / name).write_text("fixture")
    build = tmp_path / "ci"
    build.mkdir()
    guard = build / "validate_build_index.py"
    requirements = build / "tooling-requirements.txt"
    guard.write_text("initial guard")
    requirements.write_text("initial tooling")
    monkeypatch.setattr(acceptance, "__file__", str(tmp_path / "tests" / "acceptance.py"))
    acceptance.source_digest.cache_clear()
    try:
        yield tmp_path, acceptance, inputs
    finally:
        acceptance.source_digest.cache_clear()


def test_source_digest_covers_build_code_and_hashed_tooling_requirements(digest_workspace):
    root, acceptance, _ = digest_workspace
    first = acceptance.source_digest()
    (root / "ci" / "validate_build_index.py").write_text("changed guard")
    acceptance.source_digest.cache_clear()
    second = acceptance.source_digest()
    assert second != first
    (root / "ci" / "tooling-requirements.txt").write_text("changed hashed tooling")
    acceptance.source_digest.cache_clear()
    assert acceptance.source_digest() != second


@pytest.mark.parametrize(
    "name",
    (
        "deploy/Dockerfile.postgres",
        "deploy/pgbackrest.conf.example",
        "src/static/icon.svg",
        "src/static/vendor/CHECKSUMS",
        "ci/source.tar.gz",
    ),
)
def test_source_digest_covers_every_copied_source_and_deployment_input(digest_workspace, name):
    root, acceptance, _ = digest_workspace
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"initial input")
    first = acceptance.source_digest()
    path.write_bytes(b"changed input")
    acceptance.source_digest.cache_clear()
    assert acceptance.source_digest() != first


@pytest.mark.parametrize("name", ("ci/linked-input", "manage.py", "src"))
def test_source_digest_rejects_symbolic_inputs_without_reading_their_target(
    digest_workspace, monkeypatch, name
):
    root, acceptance, _ = digest_workspace
    path = root / name
    if name == "src":
        path.mkdir()
    else:
        path.write_bytes(b"fixture")
    original_link = Path.is_symlink
    original_read = Path.read_bytes
    monkeypatch.setattr(Path, "is_symlink", lambda value: value == path or original_link(value))

    def read(value):
        assert value != path, "Linked source input must not be read."
        return original_read(value)

    monkeypatch.setattr(Path, "read_bytes", read)
    with pytest.raises(ValueError, match="symbolic"):
        acceptance.source_digest()


@pytest.mark.parametrize("name", ("src/__pycache__/fixture.pyc", "src/fixture.pyc"))
def test_source_digest_excludes_generated_python_bytecode(digest_workspace, name):
    root, acceptance, _ = digest_workspace
    first = acceptance.source_digest()
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"generated fixture")
    acceptance.source_digest.cache_clear()
    assert acceptance.source_digest() == first


def test_source_digest_cannot_hide_a_removed_file_inside_binary_content(digest_workspace):
    root, acceptance, _ = digest_workspace
    first_path = root / "ci" / "first-input"
    second_path = root / "ci" / "second-input"
    first_path.write_bytes(b"A")
    second_path.write_bytes(b"B")
    first = acceptance.source_digest()
    first_path.write_bytes(b"A\0ci/second-input\0B")
    second_path.unlink()
    acceptance.source_digest.cache_clear()
    assert acceptance.source_digest() != first


def test_source_digest_uses_the_same_case_sensitive_path_order_on_every_os(digest_workspace):
    root, acceptance, inputs = digest_workspace
    (root / "ci" / "Z.py").write_bytes(b"uppercase fixture")
    (root / "ci" / "a.py").write_bytes(b"lowercase fixture")
    expected = hashlib.sha256()
    for path in sorted((root / "ci").iterdir(), key=lambda path: path.relative_to(root).as_posix()):
        expected.update(path.relative_to(root).as_posix().encode())
        expected.update(b"\0" + hashlib.sha256(path.read_bytes()).digest() + b"\0")
    for name in inputs:
        expected.update(name.encode() + b"\0" + hashlib.sha256((root / name).read_bytes()).digest() + b"\0")
    assert acceptance.source_digest() == expected.hexdigest()


def test_application_runtime_supports_declared_debian_and_alpine_bases_without_root():
    recipe = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    runtime = recipe.split(" AS runtime", 1)[1]
    assert "/etc/alpine-release" in runtime and "/etc/debian_version" in runtime
    assert "apk add --no-cache tzdata" in runtime
    assert "addgroup -S -g 10001 scorecard" in runtime
    assert "groupadd --system --gid 10001 scorecard" in runtime
    assert "Unsupported runtime base" in runtime and "exit 1" in runtime
    assert "USER 10001:10001" in runtime


@pytest.mark.parametrize(
    ("name", "stage"),
    (("Dockerfile", " AS runtime"), ("deploy/Dockerfile.alpine", "FROM ${POSTGRES_IMAGE}")),
)
def test_alpine_runtime_applies_signed_stable_security_updates_before_installing_packages(name, stage):
    recipe = (ROOT / name).read_text(encoding="utf-8")
    runtime = recipe.rsplit(stage, 1)[1]
    assert runtime.index("apk upgrade --no-cache") < runtime.index("apk add --no-cache")
    assert "--allow-untrusted" not in runtime and "/edge/" not in runtime
    assert "USER 10001:10001" in runtime or "USER postgres" in runtime


@pytest.mark.parametrize(
    ("path", "name", "public", "allowed"),
    (
        ("artifacts/trivy-fixture.json", "GPG", True, True),
        ("src/fixture.py", "GPG", True, False),
        ("artifacts/trivy-fixture.json", "GPG", False, False),
        ("artifacts/trivy-fixture.json", "API", True, False),
    ),
)
def test_secret_scan_public_fingerprint_control_never_exempts_source_or_credentials(
    path, name, public, allowed
):
    config = tomllib.loads((ROOT / ".gitleaks.toml").read_text(encoding="utf-8"))
    row = next(
        item for item in config["allowlists"] if "public CPython signing fingerprint" in item["description"]
    )
    assert row["condition"] == "AND" and row["regexTarget"] == "match"
    assert row["targetRules"] == ["generic-api-key"]
    fingerprint = "7169605F62C751356D054A26A821E680E5FA6305" if public else "F" * 40
    match = name + "_KEY=" + fingerprint
    assert (
        any(re.search(pattern, path) for pattern in row["paths"])
        and any(re.search(pattern, match) for pattern in row["regexes"])
    ) == allowed
