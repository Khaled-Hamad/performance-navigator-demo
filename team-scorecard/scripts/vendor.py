"""Download pinned public libraries; use --verify for offline integrity checks."""

import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src/teamscorecard/static/vendor"
ASSETS = {
    "htmx.min.js": "https://cdn.jsdelivr.net/npm/htmx.org@2.0.8/dist/htmx.min.js",
    "alpine-csp.min.js": "https://cdn.jsdelivr.net/npm/@alpinejs/csp@3.15.8/dist/cdn.min.js",
    "echarts.min.js": "https://cdn.jsdelivr.net/npm/echarts@6.0.0/dist/echarts.min.js",
    "HTMX-LICENSE": "https://cdn.jsdelivr.net/npm/htmx.org@2.0.8/LICENSE",
    "ALPINE-LICENSE": "https://cdn.jsdelivr.net/gh/alpinejs/alpine@v3.15.8/LICENSE.md",
    "ECHARTS-LICENSE": "https://cdn.jsdelivr.net/npm/echarts@6.0.0/LICENSE",
}


def main():
    if "--verify" in sys.argv:
        for line in (ROOT / "CHECKSUMS").read_text().splitlines():
            expected, name = line.split("  ", 1)
            actual = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            if expected != actual:
                raise SystemExit(f"Vendored file integrity failed: {name}")
        print("Vendored libraries and licences verified.")
        return
    ROOT.mkdir(parents=True, exist_ok=True)
    for name, url in ASSETS.items():
        with urllib.request.urlopen(url, timeout=60) as response:
            (ROOT / name).write_bytes(response.read())
    checksums = [f"{hashlib.sha256((ROOT / name).read_bytes()).hexdigest()}  {name}" for name in ASSETS]
    (ROOT / "CHECKSUMS").write_text("\n".join(checksums) + "\n")


if __name__ == "__main__":
    main()
