import hashlib
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def source_digest():
    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    for directory in ("src", "tests", "scripts", "deploy", "ci"):
        if (root / directory).is_symlink():
            raise ValueError("Source inputs cannot be symbolic links.")
        for path in sorted((root / directory).rglob("*"), key=lambda path: path.relative_to(root).as_posix()):
            if "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            if path.is_symlink():
                raise ValueError("Source inputs cannot be symbolic links.")
            if not path.is_file():
                continue
            digest.update(path.relative_to(root).as_posix().encode())
            digest.update(b"\0" + hashlib.sha256(path.read_bytes()).digest() + b"\0")
    for name in (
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
    ):
        if (root / name).is_symlink():
            raise ValueError("Source inputs cannot be symbolic links.")
        digest.update(name.encode() + b"\0" + hashlib.sha256((root / name).read_bytes()).digest() + b"\0")
    return digest.hexdigest()
