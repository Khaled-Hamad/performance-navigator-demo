"""Private, read-only authenticated ZAP spider and passive baseline.

The scanner accepts the loopback test server's ephemeral TLS certificate.
Only fictional acceptance data may be scanned by this helper.
"""

import hashlib
import json
import re
import secrets
import socket
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path


def baseline(java, jar, home, target, cookie, report):
    parsed = urllib.parse.urlsplit(target)
    if parsed.scheme != "https" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError("This isolated helper scans only an explicit HTTPS loopback test server.")
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    key = secrets.token_urlsafe(32)
    command = [
        str(java),
        "-Djava.awt.headless=true",
        "-jar",
        str(jar),
        "-daemon",
        "-host",
        "127.0.0.1",
        "-port",
        str(port),
        "-dir",
        str(home),
    ]
    for config in (
        f"api.key={key}",
        "api.addrs.addr.name=127.0.0.1",
        "api.addrs.addr.regex=false",
        "start.checkForUpdates=false",
        "start.downloadNewRelease=false",
        "start.checkAddonUpdates=false",
        "start.installAddonUpdates=false",
        "start.installScannerRules=false",
        "spider.processForm=false",
        "spider.postForm=false",
        "spider.parseComments=false",
        "spider.maxDuration=1",
        "spider.maxDepth=6",
        "spider.thread=2",
    ):
        command.extend(["-config", config])
    origin = f"{parsed.scheme}://{parsed.netloc}"
    api_base = f"http://127.0.0.1:{port}/JSON"

    def api(component, action, name, **parameters):
        parameters["apikey"] = key
        url = f"{api_base}/{component}/{action}/{name}/?" + urllib.parse.urlencode(parameters)
        with urllib.request.urlopen(url, timeout=30) as response:
            data = json.load(response)
        if "code" in data:
            raise RuntimeError(f"ZAP API {component}/{name}: {data.get('message', data['code'])}")
        return data

    with (home / "launcher.log").open("wb") as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(120):
                if process.poll() is not None:
                    raise RuntimeError("ZAP failed to start; inspect its isolated launcher.log.")
                try:
                    version = api("core", "view", "version")["version"]
                    break
                except OSError:
                    time.sleep(1)
            else:
                raise TimeoutError("ZAP startup timed out.")
            context_id = api("context", "action", "newContext", contextName="loopback")["contextId"]
            api(
                "context",
                "action",
                "includeInContext",
                contextName="loopback",
                regex=re.escape(origin) + r"/.*",
            )
            api("context", "action", "setContextInScope", contextName="loopback", booleanInScope="true")
            api(
                "replacer",
                "action",
                "addRule",
                description="isolated acceptance session",
                enabled="true",
                matchType="REQ_HEADER",
                matchRegex="false",
                matchString="Cookie",
                replacement=cookie,
                url=re.escape(origin) + r"/.*",
            )
            scan = api(
                "spider",
                "action",
                "scan",
                url=target,
                contextName="loopback",
                subtreeOnly="true",
                recurse="true",
            )["scan"]
            deadline = time.monotonic() + 180
            while int(api("spider", "view", "status", scanId=scan)["status"]) < 100:
                if time.monotonic() > deadline:
                    raise TimeoutError("ZAP read-only spider timed out.")
                time.sleep(1)
            deadline = time.monotonic() + 300
            while int(api("pscan", "view", "recordsToScan")["recordsToScan"]):
                if time.monotonic() > deadline:
                    raise TimeoutError("ZAP passive queue timed out.")
                time.sleep(1)
            urls = api("core", "view", "urls", baseurl=origin)["urls"]
            if not any("/console" in url for url in urls):
                raise RuntimeError("The authenticated console was not reached by ZAP.")
            alerts = api("core", "view", "alerts", baseurl=origin, start=0, count=5000)["alerts"]
            metadata = [
                {
                    "rule": row["pluginId"],
                    "risk": {"Informational": 0, "Low": 1, "Medium": 2, "High": 3}[row["risk"]],
                    "name": row["name"],
                    "path": urllib.parse.urlsplit(row["url"]).path,
                }
                for row in alerts
            ]
            failures = [row for row in metadata if row["risk"] >= 2]
            result = {
                "tool": "ZAP",
                "version": version,
                "context_id": context_id,
                "authenticated_session_sha256": hashlib.sha256(cookie.encode()).hexdigest(),
                "urls": len(urls),
                "alerts": metadata,
                "status": "failed" if failures else "passed",
                "active_scan": False,
            }
            report = Path(report)
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_text(json.dumps(result, indent=2), encoding="utf-8")
            if failures:
                raise AssertionError(
                    f"ZAP found {len(failures)} Medium/High alerts; inspect the redacted report."
                )
            return result
        finally:
            if process.poll() is None:
                try:
                    api("core", "action", "shutdown")
                    process.wait(timeout=20)
                except (OSError, RuntimeError, subprocess.TimeoutExpired):
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=10)
