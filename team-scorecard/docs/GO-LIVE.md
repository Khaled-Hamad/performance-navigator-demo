# Go-live evidence and outstanding acceptance

**Status (28 November): local correctness, full-size performance, image
scans and an isolated SQL-backed Linux bootstrap pass. Production release
remains blocked.** The last supported Caddy candidate examined still has two
High advisories. No production service or images were published by these checks;
source publication does not authorize cloud spending or close release gates.

## 28 November SQL-backed Linux image bootstrap

The already scanned app image
`sha256:8d33ca943b2a8a6e91bb939fec3547c79776d02bdb6b3b95c677e6bdadcaa30d`
ran on source
`76bd7800f8bb2b683fab0a0cc3e12a59a7cd746eddb6c06603f7f3debcc7037f`.
The guest and host verified the same saved image archive. The container used
the original PostgreSQL **16.15** server via a pinned, loopback-only SSH
forward to a Unix socket. It used the existing SCRAM authentication rules,
a fresh disposable database and separate temporary logins. The original
database password stayed on the host. No second database server or public
ports were used.

- **Bootstrap:** the non-superuser owner ran the shipped `tsc_bootstrap
  --update` in the actual image against an empty database. It created 68
  tables, four roles and two seeded teams with no migrations pending. A
  second invocation preserved one active fictional invitation and an edited
  setting.
- **Runtime:** a separate non-owner login was denied table creation
  (SQLSTATE `42501`). The UID/GID 10001 read-only container collected static
  assets and consumed a real queued tick. `/healthz` returned 204 and
  `/readyz` changed from 503 without a worker heartbeat to 204 afterward.
  The private sign-in page rendered and anonymous workspace access redirected
  to sign-in. These were ASGI requests, not a network TLS test.
- **Cleanup:** independently verified zero probe databases or logins remained,
  the authentication rules were unchanged, and the forward, temporary
  guest files, containers and volume were removed. The original server was
  left running for its owner.

Evidence: `artifacts/linux-sql-image-2026-11-28.json`. No application source
changed, and the existing full non-load and load results were not repeated.
This tests same-version bootstrap and runtime privileges, not an upgrade from
another release, SQL-backed Compose, published images, physical PITR, or a
production network.

The portable guest had GNU Make 4.4.1, Docker 26.1.5 and Compose 2.26.1.
It did not have Gitleaks, Trivy, Firefox, geckodriver, Java or the official
`zap-baseline.py` launcher installed. Adding those tools alone would not
unblock full `make ci`: it still requires a clean supported Caddy image, the
release images pinned by registry manifest digest, an authenticated HTTPS
staging target, independent encrypted recovery, and fresh operator acceptance
evidence. The shipped Compose file requires its own database and healthy
physical backup services; this single-image probe did not change that graph.

## 27 November scoped analytics projection

Source SHA-256:
`76bd7800f8bb2b683fab0a0cc3e12a59a7cd746eddb6c06603f7f3debcc7037f`.
The aggregate analytics pages fetch only the selected engineer and team data
needed for scoring/rendering, not joined accounts, email addresses, roles or
shifts that the pages do not render. Unfiltered engineer options reuse the
scoped report rows; filtered views retain the same authorized set of options.
The repository gives the shared evaluator only the facts within each period,
and skips resolving target inputs for summary-only evaluations.

The distinct optimization passed **19 focused analytics, privacy and golden
checks** and the unchanged, separate uninstrumented **200 engineers / 365 days /
52,200 logs / 104,400 time entries** benchmark in **230.55 seconds**:

| Metric | Budget | Observed |
|---|---:|---:|
| My Day max | <500 ms | **204.248 ms** |
| Submit max | <800 ms | **226.662 ms** |
| P1 uncached p95 | <1,500 ms | **1,147.820 ms** |
| P1 cached p95 | <1,500 ms | **342.640 ms** |
| F5 all engineers | <60 s | **3.031 s** |
| Tick max | <2,000 ms | **74.493 ms** |

All 20 uncached P1 samples met the limit. Profile wall time in the view was
**1.890 s**, down from **2.723 s** in the prior source's instrumented sample;
form rendering decreased from **0.573 s to 0.211 s**. The instrumented profile
is not a budget measurement, and the passing native run is not evidence of
stable production latency. This was not an unchanged favorable retry. Earlier
failures are preserved below. See `artifacts/performance-p1-projection-2026-11-27.json`,
`performance-profile-p1-projection-2026-11-27.txt` and
`pytest-load-p1-projection-2026-11-27.xml`.

The first full correctness run on this source had 570 passes and one
Hypothesis health-check failure while drawing inputs for the quarter-calendar
property test. Hypothesis reported about three seconds for an integer draw
after only two valid inputs; no application assertion failed. The original
report is `artifacts/pytest-p1-healthcheck-failed-2026-11-27.xml`. The health
check and the test are unchanged; that run does not count as acceptance.

The unchanged full suite then passed **571 tests** on PostgreSQL 16.15
with no failures, errors, skips or warnings in **3,208.22 seconds**. The load
test was run separately as described above. Combined coverage is
**95.3607602851%** across 6,133 statements and 1,864 branches. Rules and
repository statement/branch coverage is 100%; every service coverage bar
passes. The source-bound inventory records 89 URL leaves, 22 resources,
six roles, three scopes, 20,491 permission/CSRF controls, 168 job/calendar
cases and 175 references validated against the passing run.

Real Firefox workflows passed. Nu accepted **80 pages and one email** with
zero diagnostics. Bounded passive ZAP 2.17.0 covered **127 URLs** with
**1,142 informational alerts** and no Low/Medium/High; no active scan ran.
The final JUnit SHA-256 is
`bc84a33e43c4ce4cfa1258c59513bd044e0b7452791cef4360b4e171a74a6581`.
Reports: `artifacts/pytest.xml`, `pytest-p1-projection-confirmation-2026-11-27.txt`,
`coverage.json`, `acceptance-inventory.json`, `html-validation.json`, and
`zap-baseline.json`. This does not replace manual accessibility review.

The same source built Linux app image
`sha256:8d33ca943b2a8a6e91bb939fec3547c79776d02bdb6b3b95c677e6bdadcaa30d`.
All **221** build inputs matched. Both the guest and local archive had SHA-256
`9ca25088231d8c4664143359d7b29aad25137e0a3739242d5ab5b072dec305b5`.
The isolated workload ran as UID/GID 10001 with a read-only root, zero
capabilities and no new privileges. Liveness, database-unavailable readiness
and bounded static response probes passed; this did not exercise deployment
or a Linux database connection. Trivy found no High/Critical in the actual
app archive or filesystem, and all 60 Docker recipe checks passed.
See `artifacts/linux-app-input-parity-p1-projection-2026-11-27.json`,
`trivy-app-p1-projection-2026-11-27.json` and
`trivy-filesystem-p1-projection-2026-11-27.json`.

The five backup build inputs were unchanged, but a new scan of the
checksum-verified November 19 archive found High CVE-2026-86144 in
libxml2 2.13.9-r2. The existing signed-Alpine recipe successfully rebuilt
the backup image with **libxml2 2.13.9-r5**, without changing a source input.
New image:
`sha256:15746b11d0e36b3ac62aeab509d0dfe9dc3c829e2aa83a6e075ddd5d3a85b3b2`.
Guest/archive SHA-256:
`6b801c994082dafb187b1bcc6d5d4735e32ce3ff4511a8441f0142db9a0b1186`.
The actual derived archive has zero High/Critical findings. The nonroot,
read-only and capability probes pass with PostgreSQL 16.16 and pgBackRest
2.60.0; restore checksum-page-error still defaults to `y`. This is not a
physical restore or live deployment. The original failing scan and rebuilt
scan are retained as `artifacts/trivy-backup-p1-projection-before-rebuild-2026-11-27.json`
and `trivy-backup-p1-projection-2026-11-27.json`.

Ruff, mypy, Django deploy and migration checks, vendored asset verification,
Bandit, and all seven Semgrep controls passed. The frozen dependency lock is
unchanged; the strict dependency audit, current Python SBOM, and redacted
secret scan are recorded alongside the source and image evidence. The
disposable guests were shut down and their temporary credentials removed.

Public upstream metadata still lists **Caddy 2.11.9** as its latest release.
A fresh scan of the pinned candidate confirms High CVE-2026-116587 in
go-jose/v3.0.5 and High CVE-2026-78661 in x/net v0.60.0. Its advisory gate
still fails, so production deployment, independent physical recovery and
live-provider/manual signoff remain open. See `artifacts/trivy-caddy-2.11.9-2026-11-27.json`.

## 27 November earlier latency iterations

Previous source SHA-256:
`a0e8a0f1c774b56dbabb1a4cd5eb8cff8cbb42611e54d8431336c7f8ae057886`.
The app compiles the fixed workspace templates at startup without rendering a
request, touching personal data or caching HTML. My Day avoids repeat setting,
holiday and serialization work. Analytics reuses matching ranges once per
request, reads only the required score dates, and leaves time-analysis matrices
off of HTML pages that do not render them. Explicit CSV exports retain their
existing contents and scope. The rules engine retains the working-time hierarchy,
exact sums, and final-record/latest-backlog semantics.

These are distinct code iterations, not repeat attempts selected for a
favorable result. All used the unchanged **200 engineers / 365 days / 52,200
logs / 104,400 time entries** dataset and SPEC 17.8 thresholds on native
PostgreSQL. **Uncached P1 was the sole remaining failed metric on these sources.**

| Iteration | My Day max (<500 ms) | Submit max (<800 ms) | Uncached P1 p95 (<1,500 ms) | Cached P1 p95 | F5 (all 200) | Tick max |
|---|---:|---:|---:|---:|---:|---:|
| Startup and period reuse | 165.353 ms | 185.578 ms | **1,917.624 ms** | 456.714 ms | 3.150 s | 62.995 ms |
| Single-pass scoring | 288.082 ms | 163.336 ms | **2,049.745 ms** | 451.734 ms | 2.771 s | 54.378 ms |
| Prior report projection | 182.416 ms | 232.921 ms | **2,296.311 ms** | 523.351 ms | 3.520 s | 84.249 ms |

The prior request profile shows **2.723 s** cumulative view wall time:
report assembly **1.673 s**, including **0.805 s** in 1,600 distinct scores
and **0.628 s** repository setup; rendering **0.968 s**, including **0.573 s**
in form presentation. SQL compiler execution was **0.420 s** cumulative.
These profile times overlap and are not uninstrumented budget samples.
That load had **7 of 20** uncached P1 samples above threshold. A trial
flat engineer selector preserved the 201 options, attributes and escaping, but
saved only **13.4 ms** median in an isolated widget measurement. It was not
shipped. Removing more scored weeks, selectable rows or displayed anomalies
would change the requirement; the data do not support attributing the
remaining deficit solely to host conditions.

Raw samples and profiles are `artifacts/performance-{latency,latency-v2,latency-v3}-2026-11-27.json`
and the matching `performance-profile-*` files; benchmark JUnit and raw logs
are saved separately. The **58 targeted tests** passed on that source,
including golden and negative controls, native date windows, scoped
permissions, exact alias CSVs, and startup compilation without a render.

The prior full PostgreSQL 16.15 suite passed **571 tests**, one load
deselected for its separate execution, with **zero failures, errors, skips or
warnings** in **3,484.08 seconds**. Combined coverage is **95.3584386338%**
across 6,127 statements and 1,866 branches. All rules/repository statements
and branches are covered and the service coverage bars pass. The finite
inventory validates 89 URL leaves, 22 resources, six roles, three scopes,
20,491 permission/CSRF controls, 168 job/calendar cases and 175 references
against the complete passing run. Actual Firefox journeys passed; Nu
accepted 80 pages and one email with zero diagnostics. Bounded passive ZAP
2.17.0 covered 116 URLs with 1,130 informational alerts and none
Low/Medium/High; no active scan ran.

JUnit SHA-256:
`f1607feee35d15788be71c8b52076bfec1d5a59eb6b5be797ebe225fcb95a3d7`.
See `artifacts/pytest-pre-p1-projection-2026-11-27.xml`,
`pytest-latency-final-2026-11-27.txt`, `coverage-pre-p1-projection-2026-11-27.json`,
`acceptance-inventory-pre-p1-projection-2026-11-27.json`,
`html-validation-pre-p1-projection-2026-11-27.json` and
`zap-baseline-pre-p1-projection-2026-11-27.json`.

That source produced Linux image
`sha256:8cf6c8972f5e382068a194b0ee7f3eff558d861cd1b96d6701420ee576e9719b`
under actual `make build`. All **221** image inputs matched, and the local
and guest image archive SHA-256 was
`64e28a92fb549ea8f7b10166eb2b62dbb65b636ee8b02f6e6a05084f70a0b17c`.
Hardened UID/GID 10001, read-only root, static volume ownership, zero
capabilities, and bounded ASGI liveness/static probes passed. Trivy found
no High/Critical in the actual archive or filesystem. See
`artifacts/linux-app-input-parity-latency-final-2026-11-27.json`,
`linux-app-asgi-latency-final-2026-11-27.json` and
`trivy-app-latency-final-2026-11-27.json`. Ruff, mypy, Django deploy and
migration checks, vendor, Bandit and Semgrep passed. The frozen lock is
unchanged, and all five backup build inputs match the historical archive
(`linux-backup-input-parity-latency-final-2026-11-27.json`). The guest was shut down;
the app image remained local, with no database or deployment tested there.

## 27 November pre-latency native acceptance

Source SHA-256:
`8c4dba58cb98ce0f46b9544bbb4e5d979c49a3a96a27eb92b8dcf885cd4f7740`.
JUnit SHA-256:
`723cb2dda413ee9f23b77ada38b901efd80cf2ff96f653b670ccd2d882253812`.

| Gate | Fresh result |
|---|---|
| Complete non-load suite | **570 passed**, one load deselected for its separate uninstrumented run, zero failures, errors, skips or warnings; **3,689.05 seconds** on PostgreSQL 16.15. Includes the golden rules, permissions, actual queue/concurrency, Firefox MFA and logical restore checks. |
| Coverage | **95.3186119874%** combined statement/branch coverage across 6,083 statements and 1,842 branches. Every rules/repository statement and branch is covered. All prescribed service bars pass. |
| Finite inventory | **89** URL leaves, **22** resource slugs, **six** roles, **three** scopes, **20,491** permission/CSRF controls (15,594 GET, 4,840 POST, 54 PUT, 3 DELETE), **168** job/calendar cases. **175** inventory references validated against all 570 passing tests. |
| Browser and HTML | Actual Firefox invitation/TOTP, both themes at desktop/360 px, leave and schedule publication, review, skills and career workflows. Nu accepts **80 pages and one email**, zero diagnostics. |
| Passive ZAP 2.17.0 | **93 URLs** and **588 informational alerts**, none Low/Medium/High, active scan off. This bounded crawl is not an exhaustive audit. |

Reports: `artifacts/pytest-pre-latency-2026-11-27.xml`,
`pytest-full-2026-11-27.txt`, `coverage-pre-latency-2026-11-27.json`,
`acceptance-inventory-pre-latency-2026-11-27.json`,
`html-validation-pre-latency-2026-11-27.json` and
`zap-baseline-pre-latency-2026-11-27.json`. The external release runner still fails closed without
Docker and the official `zap-baseline.py` launcher on the native host; GNU Make
is absent there. Running the local checks directly does not replace `make ci`,
deployment, physical restore, real devices or independent approval.

## 27 November pre-repair performance baseline

Both separate uninstrumented runs used the same source and unchanged test,
sample sizes and thresholds: **200 engineers / 365 days / 52,200 daily logs /
104,400 time entries**, on the native Windows host with actual PostgreSQL.

| Metric | Budget | First | Unchanged repeat |
|---|---|---|---|
| My Day maximum | <500 ms | **743.202 ms** | **822.214 ms** |
| Submit maximum | <800 ms | 374.624 ms | 300.047 ms |
| P1 uncached p95 | <1,500 ms | **2,485.390 ms** | **4,275.502 ms** |
| P1 cached p95 | <1,500 ms | 410.522 ms | 905.344 ms |
| F5 (all engineers) | <60 s | 2.501 s | 3.673 s |
| Tick maximum | <2,000 ms | 67.378 ms | 79.545 ms |

Neither run passed. Raw JSON, profiler output and JUnit are retained with
`first-failed-2026-11-27` and `confirmation-failed-2026-11-27` suffixes.
The same P1 budget also failed in one November 19 attempt; a favorable
historical repeat does not establish a stable current release budget.

The cold My Day diagnostic spent **345 ms of 519 ms** under template loading
and rendering (including template-library imports); its three warm requests
were **55–74 ms**. This points to first-render cost, not a warm-path
latency failure. The P1 failure profiles spend most of their time in report
facts/scoring and rendering, not in one query or the navigation lookup.
Eight alternating cold requests on the same 200-engineer fixture kept query
count and outputs equal. A request-local repeated-score reuse prototype
reduced median Python CPU from **1,305 to 1,227 ms** and median wall time from
**1,467 to 1,347 ms**; its slowest result was still **1,504 ms**, and it did
not address My Day. This instrumented comparison is diagnostic only, not a
budget pass. No performance prototype was shipped.

The 48 aggregate host samples overlapping the unchanged repeat showed
**18–47%** CPU, scheduler queue **0–35** (median **0**), and disk transfers
under **1 ms**. They show variable conditions, not a proven cause of the
request spikes. See `artifacts/performance-diagnostic-2026-11-27.json`,
`performance-profile-my-day-diagnostic-2026-11-27.txt` and
`load-host-confirmation-2026-11-27.csv`. Keep the performance gate blocked
until there is a verified fix and stable unchanged-budget evidence.

## 27 November pre-latency Linux and source gates

Application source SHA-256:
`8c4dba58cb98ce0f46b9544bbb4e5d979c49a3a96a27eb92b8dcf885cd4f7740`.
The first complete suite passed 565 of 570 tests. All five failures came from
the same sidebar query selecting unnecessary private profile fields in the
engineer directory for five roles. The navigation now checks whether a
profile exists without selecting those fields; all 14 focused directory and
workspace presentation checks pass. The first full result is preserved in
`artifacts/pytest-pre-profile-fix.xml` and
`artifacts/pytest-full-2026-11-26-pre-profile-fix.txt`, not counted as acceptance.

| Gate | Fresh result |
|---|---|
| Actual Linux app image | `make build` produced local image `sha256:3f3f2f4138e501d919426090537521cd6a6481d01239a7db500fad3712b71149`, amd64, Alpine 3.24.4. Input parity compared **221** current COPY/recipe inputs with the transferred build archive. Guest and local image archive hashes both equal `1a596967d244c607973d913f9f50c1f42a69aee80cfa5642ad8254f85460ec9f`. |
| Hardened app runtime | UID/GID 10001, read-only root, owned writable static volume, no new privileges or effective capabilities. ASGI liveness **204**, readiness without a database **503**; CSS and 1,117,939-byte ECharts match their collected hashes with chunks no larger than **65,536** bytes, Python warnings treated as errors. |
| Trivy and source | Actual final app archive and source scan: zero High/Critical. The filesystem check includes all **159** locked packages and **60** passing checks across all three Docker recipes. Ruff, mypy, Django deploy/migration, vendored checksums, Bandit, seven Semgrep controls and 155 source targets pass. |
| Dependencies and SBOM | The strict development-inclusive audit initially failed CVE-2026-132276 in `wcmatch` 8.5.2. Only this dev-only resolved dependency changed to 11.2; re-audit passes. Canonical PyPI verified **2,142** hashes across **158** registry packages. The Python CycloneDX 1.6 SBOM contains **159** components; it is not an OS or compiled-binary inventory. |
| Secrets | Gitleaks scanned the source and deliverable folder with redacted reporting; no leaks found. `artifacts/gitleaks-settled-2026-11-27.txt`. |
| Historical backup image | All **five** actual Alpine backup build inputs match the 19 November archive. The historical scan is not a fresh rebuild or advisory result for the backup image. |

See `artifacts/linux-app-input-parity-2026-11-26.json`,
`linux-app-permissions-2026-11-26.json`, `linux-app-asgi-2026-11-26.json`,
`linux-backup-input-parity-2026-11-27.json`, `trivy-app-2026-11-27.json`,
`trivy-filesystem-2026-11-27.json`, `pypi-lock-2026-11-26.json` and
`sbom-2026-11-26.cdx.json`. The first guest stopped during a rebuild after
a software-emulation CPU lockup. The intact overlay was restarted with
available host acceleration, the pinned SSH identity and firewall were
reverified, and the final build/probes/transfer completed. The guest then
exited normally; its disposable disk and keys were removed.

This is local build/runtime evidence for the app only. The image ID is not a
registry manifest digest. No SQL-backed Linux deployment, physical PITR,
live-provider, pilot or independent signoff is implied.

## 26 November authenticated workspace design

Source SHA-256:
`b7f192b0fb8c653ae6bc9e0d58585c91106601718a1fc9347e413e05c4ffdafb`.
The Navigator design is rendered by Team ScoreCard, not embedded from the
prototype. The database schema, dependencies and rules engine are unchanged.

| Gate | Fresh result |
|---|---|
| Focused native suite | **61 passed**, zero failures, skips or warnings; **729.07 seconds**. Actual PostgreSQL 16.15; role-appropriate navigation, account isolation, scoped coaching and leave, unchanged permissions and review workflows. `artifacts/workspace-design-2026-11-26.xml` |
| Firefox | Real invitation, TOTP enrollment and sign-in, desktop rail persistence, keyboard and contrast at actual 360 px and desktop widths in both themes, leave submission and approval, schedule publication/editing, skills and career workflows |
| Nu | **80 pages and one email**, zero diagnostics, including the sign-in form, account security, and populated shared check-ins. The current full run repeats these checks. |
| Passive ZAP 2.17.0 | **179 URLs**, **1,438 informational alerts** and no Low/Medium/High; active scan off. `artifacts/zap-baseline-workspace-2026-11-26.json`; not an exhaustive audit |
| Static and Django gates | Ruff lint/format, mypy, `check --deploy`, migration drift, vendored checksums, Bandit and Semgrep pass |

The prior 60-case refresh found a mobile navigation overlap and a service-worker
response that could clear a newly rotated MFA session cookie. The failure report
is retained as `artifacts/workspace-design-first-2026-11-26.xml`. The bottom bar
now has a separate layout row, and exact public assets neither read nor write the
session cookie. The cookie race has a failing-first regression; no browser,
authorization or MFA assertions were waived. WebAuthn device testing is still
outstanding.

The 61-case run is historical after the later directory query and dev-lock
corrections. GNU Make is unavailable on the native validation host. The
isolated Make image build does not satisfy `make ci` or the deployment,
physical PITR, live-provider, pilot and manual acceptance gates below.

## 19 November settled-source native acceptance

Source SHA-256:
`12066972132bf6cbfb4482a12ec22fbf30fde0c8adfdcc529c1d9151ee77a5e7`.
Earlier November 19 interrupted/failed runs and November 2 results do not
establish acceptance of this source.

| Gate | Exact fresh result |
|---|---|
| Complete nonload suite | **562 passed**, zero failures/errors/skips/warnings, one load deselected; **3,953.13 seconds**. Actual PostgreSQL 16.15, Firefox/TOTP, Nu, passive ZAP, golden/rules/services, permissions/CSRF, queues/concurrency and physical-verifier/logical-restore controls; `pytest-settled-2026-11-19.xml` and `pytest-session-settled-2026-11-19.txt` |
| Coverage | **95.3340132585%** combined statement/branch coverage; every rules/repository statement and branch **100%**, all prescribed service bars pass. 6,026 statements and 1,818 branches; checker passes |
| Finite inventory | **89** recursive URL leaves, **22** resources, **six** roles, **three** scopes, **20,491** permission controls and **168** job/calendar checks; **175** inventory references validated against all **562** successful full-run tests. Unsupported/inapplicable methods/scopes remain explicit; compiler passes |
| Browser/HTML | Actual Firefox workflows, including invitation/TOTP/assistant and both themes, pass. Nu 26.10.12 accepts **78 pages plus one email**, zero diagnostics; not independent manual WCAG signoff |
| Passive ZAP | Actual 2.17.0 bounded authenticated crawl: **184 URLs**, **1,236 informational/risk-0 alerts**, no Low/Medium/High; passive backlog drained, active scanning disabled. Installed passive rules and failure thresholds unchanged; not an exhaustive audit |
| Separate uninstrumented load confirmation | **One passed**, 562 deselected, **259.51 seconds**. **200 engineers / 365 days / 52,200 logs / 104,400 time entries**. My day max **304.452 ms** (<500), submit max **182.952 ms** (<800), P1 uncached p95 **1,296.240 ms** (<1,500), cached p95 **339.141 ms**, F5 all 200 **2.538 s** (<60), tick max **64.736 ms** (<2,000). Native shared development host, not Linux/cloud performance |

`artifacts/acceptance-inventory-settled-2026-11-19.json`,
`coverage-settled-2026-11-19.json`,
`html-validation-settled-2026-11-19.json`, `zap-baseline-settled-2026-11-19.json`,
`performance-settled-2026-11-19.json`, `performance-profile-settled-2026-11-19.txt`,
`pytest-load-settled-2026-11-19.xml` and
`load-confirmation-2026-11-19.txt` preserve that run's results. The first
separate load run **failed** with P1 uncached p95
**2,333.688 ms** in 259.53 seconds; its other budgets passed.
`performance-failed-2026-11-19.json`, `performance-profile-failed-2026-11-19.txt`,
`pytest-load-failed-2026-11-19.xml` and `load-session-settled-2026-11-19.txt`
retain that failure. No application/test/sampling/threshold change was made
between the two load measurements, and no specific external cause is proven.
The passing confirmation is not a guarantee of stable production latency;
immutable Linux deployment performance remains an outstanding gate.

Actual browser enrollment exposed a session race, not a reason to bypass MFA:
authenticated public PWA requests updated activity and could overwrite a
concurrently saved TOTP secret with an older whole session. A failing-first
two-session regression reproduces the lost state. Exact public assets/health
endpoints are now session-neutral; account/protected routes retain idle,
absolute and revocation enforcement. Six race cases, three expiry/revocation
controls and real Firefox enrollment pass, including the complete run above.

No assertion, scanner finding or test was waived. This is **not** a successful
complete release `make ci`, published manifests, SQL-backed Compose deployment/
bootstrap/upgrade, independent encrypted WAL/PITR/RPO/RTO/retention/outage,
production TLS/SMTP/push/devices/two-Ops/pilot or independent privacy/ASVS/manual
WCAG acceptance. Keep the full-release task open and blocked.

## 19 November advisory refresh

The strict hash-required development-inclusive Python dependency audit passes.
The initial actual-image scans using the refreshed vulnerability database found:

| Image | Fresh result |
|---|---|
| Preserved application `81e597d...` | 16 High findings in krb5-libs 1.22.2-r1; fixed in 1.22.3-r0 |
| Preserved backup `c19c678...` | 19 High findings: the same Kerberos package plus libxslt 1.1.43-r3; fixed libxslt is 1.1.43-r4 |
| Latest supported Caddy 2.11.9 Alpine | Two High findings: go-jose/v3.0.5 (no fixed v3) and x/net v0.60.0 (fixed in v0.62.0) |

`artifacts/trivy-{app,backup}-refresh-2026-11-19.json`,
`trivy-caddy-2.11.9-2026-11-19.json` and
`audit-refresh-2026-11-19.txt` retain the actual results.
The new proxy digest is
`caddy@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0`;
it is not accepted. The Alpine recipes now upgrade inherited runtime packages
from their configured signed stable repositories. Both actual rebuilt images
pass their refreshed scans, as recorded below. No cloud spending or second
PostgreSQL server is authorized, and no release-success record is issued.

## 19 November supported-Alpine Linux evidence

The actual supplied `make build` and `make build-database-alpine` targets passed
in the verified disposable Linux guest at source SHA-256
`98d97b0360c9ca4c897ec738af78b74ebf5179ae37475affdd53e4404fe4533a`.
Application bytecode compilation remains enabled; its builder-only documented
timeout is 600 seconds under software emulation. A transient Alpine DNS failure
during the first backup build was followed by an ordinary successful retry,
without disabling TLS, signatures, assertions or package checks.

After the session-race correction, `make build` and the hardened application
runtime probes passed again on the **actual current acceptance source**
`12066972132bf6cbfb4482a12ec22fbf30fde0c8adfdcc529c1d9151ee77a5e7`.
All **221** application COPY/recipe comparison inputs match its preserved
actual Make archive, combined SHA-256
`b1c6e8ab44490b56d1558dfdb96e72fe2096ff01400e5d7d6913e0907e7462c4`.
All **five** backup recipe/Make/source/script inputs independently match the
earlier actual backup Make archive, combined SHA-256
`b3494397e6642e75484889b097873a51ee1b5b87698054458343deded87218bd`.
No newer backup Make execution is claimed. The earlier `67190d3b...`
application image and its whole-tree parity predate the middleware fix and
are superseded, not current application-image acceptance.

| Check | Fresh observed result |
|---|---|
| Application image | `sha256:64ec3a5d92af584f37bd255bd8f379c97cdaafb5f849eb4441dbbc35583540cc`, amd64, UID/GID 10001, Alpine 3.24.4; nonroot, owned writable static volume, read-only root, no new privileges and zero effective capabilities |
| Backup/database image | `sha256:cb5534620133cbf9b93d58345d88c31b8eb7134c618039e16a5e0632be643471`, amd64, user `postgres`; PostgreSQL 16.16 and pgBackRest 2.60.0; owned runtime tmpfs, no inherited gosu/compiler/Meson/Ninja; restore checksum-error default remains enabled |
| Actual derived-image scans | Both transferred archives independently match their guest SHA-256 and scan with exit 0, **zero High/Critical**, no advisory exemptions. 38 identified application OS packages and 47 backup OS packages; compiled C binaries additionally require upstream advisory review |
| Bounded Linux ASGI | Collected CSS and 1,117,939-byte ECharts match their hashes, largest response chunk 65,536 bytes, Python warnings treated as errors, liveness 204 and deliberately unavailable-database readiness 503. Not SQL connectivity or TLS acceptance |
| Compose configuration | Actual Linux CLI accepts all five S3/POSIX/development/restore combinations with local tags and transient fixtures. Syntax only, not a deployed SQL-backed composition, bootstrap, upgrade or independent recovery |
| Cleanup | Guest shut down and exited successfully; seed server stopped; inspected disposable overlay and client keys removed. Native functional/load checks finished; the original parent-owned PostgreSQL is no longer needed by this session and was not stopped here |

`artifacts/linux-session-image-build.json`,
`linux-session-build-input-parity.json`, `linux-session-container-permissions.json`,
`linux-session-asgi.json`, `linux-nov19-image-build.json`,
`linux-nov19-backup-runtime.txt`, `linux-nov19-compose-syntax.json`,
`trivy-app-session-2026-11-19.json` and
`trivy-backup-settled-2026-11-19.json` preserve the evidence.
These image IDs are local, **not published registry manifest digests**.
The initial failed image reports remain failed historical evidence.

Fresh source gates also pass: Ruff/formatting 223 files, mypy 145 modules,
vendored assets/licences, deployment checks with no silenced issues, no migration
drift, Bandit, seven Semgrep negative controls and 155 source targets with zero
findings, strict hash-required development-inclusive Python audit, and actual
Trivy source/development-dependency policy detection across all three recipes
(60 passing checks, no High/Critical findings).
The Python-only SBOM is not the OS/C-binary inventory.
Final post-documentation strict dependency audit and Python SBOM refresh pass.
The approximately 20.9 MB Gitleaks source/deliverable scan finds no leaks;
actual negative controls still detect all three source/credential cases and
accept only the exact independently verified public signing fingerprint in
image metadata. `gitleaks-settled-2026-11-19.{json,txt}` retain the result.

Actual ZAP startup exposed invalid `autoupdate.*` configuration keys: a live
thread dump showed an unsolicited add-on installation wait. The helper now uses
ZAP 2.17.0's real five `start.*` keys, and its real scanner test verifies persisted
values. All installed passive rules, bounded timeouts and the Medium/High failure
threshold are unchanged. The focused real test passed in 287.55 seconds.
The failed 281-pass ZAP-startup run and later 278-pass/TOTP-failure run are not
accepted. The complete current-source run and both separate load measurements
are reported explicitly above. The guest bootstrap's exit 2 reported only the
tool's deprecated `nocloud-net` datasource label, with no initialization errors;
actual Docker, firewall, Make and runtime checks ran and their raw warnings are
retained. Python runtime warnings remained errors.

## 2 November local acceptance (historical after recipe changes)

Unversioned artifact names below now contain the newer November 19 results;
dated logs retain historical runs. Do not combine old counts with current
canonical reports.

The completed results below supersede the failed/interrupted
runs and the historical 519-test baseline. A route, model,
generic record form or passing smoke test is not acceptance of an entire phase.
SPEC.md remains the contract. Do not load real employee data or enable external
channels before privacy approval and the outstanding gates have passed.

### Settled-source native acceptance at that time

Acceptance source:
`867b37a98ace2c65c654018d99b6b1848cbca0e603f1d7ecd8ccf39daa68c204`.

| Gate | Exact fresh result |
|---|---|
| Complete nonload suite | **551 passed**, zero failures/errors/skips/warnings, one load deselected; **2,383.17 seconds**. Actual PostgreSQL 16.15, Firefox/TOTP workflows, Nu, passive ZAP, golden/rules/services, permissions/CSRF, queues/concurrency and physical-verifier/logical-restore controls; `pytest.xml` and `pytest-final-scanner-controls-run.txt` |
| Coverage | **95.2672534762%** combined statement/branch coverage; all rules and repository **100% statements/branches**, all prescribed service bars pass. 6,023 statements and 1,816 branches; `coverage.json` and `coverage.xml`, checker passes |
| Current-source finite inventory | **89** recursive URL leaves, **22** resources, **six** roles, **three** scopes, **20,491** permission controls and **168** job/calendar checks; **175** inventory references validated against all **551** successful full-run tests. Unsupported/inapplicable methods/scopes stay explicit; compiler passes |
| Browser/HTML | Actual Firefox workflows pass; Nu 26.10.12 accepts **78 pages plus one email**, zero diagnostics. Automated keyboard/contrast coverage is not independent manual WCAG signoff |
| Passive ZAP | Actual 2.17.0 authenticated bounded crawl: **210 URLs**, **2,091 informational/risk-0 alerts**, no Low/Medium/High, passive backlog drained, active scan disabled. Not an exhaustive vulnerability audit |
| Separate uninstrumented load | **One passed**, 551 deselected, **236.37 seconds**. **200 engineers / 365 days / 52,200 logs / 104,400 time entries**. My day max **301.1 ms** (<500), submit max **224.4 ms** (<800), P1 uncached p95 **1,347.5 ms** (<1,500), cached p95 **360.8 ms**, F5 all 200 **2.530 s** (<60), tick max **59.9 ms** (<2,000). Native development host, not Linux/cloud performance |
| Source gates | 223 files formatted; full lint, mypy 145 modules, deployment check with zero silenced issues, no migration drift, vendored assets/licences, strict source guards and hash-required development-inclusive audit pass. Python-only SBOM is separate from OS/C-program inventory |

`artifacts/acceptance-inventory.json`, `html-validation.json`,
`zap-baseline.json`, `performance.json`, `performance-profile.txt`,
`pytest-load.xml` and `load-settled-alpine-run.txt` preserve these results.
No thresholds were relaxed; no assertions/tests were skipped or suppressed.
This does **not** assert a successful complete release `make ci`, published
app/database/proxy manifests, full Linux SQL/Compose/bootstrap/upgrade run,
real independent encrypted WAL/PITR/RPO/RTO/retention/outage acceptance,
production domain/TLS/SMTP/push/devices, two real Ops/pilot weeks, or
independent privacy/ASVS/manual WCAG approval.

## 2 November supported-Alpine Linux evidence (historical)

Actual Make-build source SHA-256
`7e0bc32dd888e44000eb8f8fc1e08f2b5c9eaabb5afb8b466a127659b7ea8ff2`
matches on Windows and Linux. The actual supplied `make build` and
`make build-database-alpine` targets pass against immutable official bases.
Final derived-image archives were transferred and independently scanned, not
substituted with raw-base or filesystem scans.

Acceptance source at that time was
`867b37a98ace2c65c654018d99b6b1848cbca0e603f1d7ecd8ccf39daa68c204`
after test/scanner-configuration refinements. Fresh byte-for-byte comparison
with the verified archive used by those actual builds proves all **221**
Docker COPY/recipe inputs unchanged, combined input digest
`4a9a685c696cd9cdceae8b5e7b0ff933f18edba99052d6ba1a1fb7b92ccbcc92`.
`linux-current-build-input-parity.json` records both source hashes explicitly;
no new-source Make execution is claimed.

| Check | Observed result |
|---|---|
| Application image | `sha256:81e597d40f9a8e282824119f2a573714da1f8c716778f49662f7f0384aeb62f9`, amd64, UID/GID 10001; owned/writable static volume, verified read-only root, no new privileges and zero effective capabilities |
| Backup/database image | `sha256:c19c6780f9d260fe7f912c9857e83e56b83a5aa8f409c292b56d0b2baead089c`, amd64, UID/GID 70; PostgreSQL 16.15 and pgBackRest 2.60.0; owned/writable runtime tmpfs, no compiler/Meson/Ninja or inherited gosu; restore checksum errors enabled by default |
| Actual final image scans | Zero identified High/Critical findings in both final archives; no ignored/unfixed exemptions. Alpine 3.24.3 has 38 identified application OS packages and 47 backup OS packages. Manually compiled C programs still require upstream advisory review |
| Bounded Linux ASGI | Actual collected CSS 10,511 bytes and ECharts 1,117,939 bytes match their hashes; largest body chunk 65,536 bytes; warnings are errors, liveness 204 and deliberately unavailable-database readiness 503. No SQL server or TLS transport was tested |
| Source/configuration controls | 47 targeted build/source/inventory/backup/scanner tests pass. Actual Trivy scan includes all three recipes, 60 passing checks, and development dependencies; strict hash-required dependency audit and source guards pass |
| Secret scanner | Complete 19 MB source/deliverable scan passes with raw reports retained. Ten image-metadata false positives were independently verified as the public CPython signing fingerprint. A rule-local AND path/exact-public-value classification accepts only that identifier; actual original-layout controls still detect nonpublic GPG values, API values and source occurrences. No credential or advisory waiver is used |
| Compose configuration | Actual Linux CLI accepts S3/POSIX/development/restore-S3/restore-POSIX combinations using local tags and unused transient fixture configuration. This is syntax only, not published digests, deployed services, bootstrap, upgrade or physical storage acceptance |
| Cleanup | Guest shut down; attached VM and seed commands stopped; inspected disposable overlay and client key pair removed. Complete acceptance/load refresh finished; the original parent-owned PostgreSQL is no longer needed for these local checks and was not stopped by this session |

Evidence: `linux-alpine-image-build.json`, `linux-alpine-asgi-raw.txt`,
`linux-compose-syntax.json`, `trivy-linux-alpine-*-final.json` and
`trivy-filesystem-settled-alpine.json` in `artifacts/`.
These local image IDs are **not published registry manifest digests**.
The complete scanner-corrected PostgreSQL/Firefox/Nu/ZAP/coverage run,
current-source inventory and separate uninstrumented load pass as recorded
above. No application/container build input changed subsequently.

**Historical proxy/upstream result:** the examined supported public
`caddy@sha256:e70b164da81ef698b3ad19af799ea6086ce6d9e48ed4079eb9fe26f6fbf14ee5`
has nine High and one Critical finding. The latest supported upstream release
at that time was 2.11.7. OS/Go/v4 module fixes exist, but its go-jose/v3.0.5 dependency had no
patched v3 release: the official Go proxy version list stops at 3.0.5 and
CVE-2026-116587 is fixed in v4.1.6. No unsupported fork, advisory waiver or
successful proxy-image attestation is substituted. A reviewed supported
proxy image must pass before release. `trivy-caddy-supported-base.json`
contains exact installed/fixed versions.

## Historical isolated Debian Linux evidence

The disposable software-emulated Debian guest executed the actual supplied
`make build` and `make build-database` targets against immutable public base
digests. No second PostgreSQL server, cloud resource or shared-host OS/service
was created. This is isolated Linux evidence, not cloud performance, a full
Compose deployment, production TLS or WAL/PITR acceptance.

| Check | Result |
|---|---|
| Intermediate build source (superseded) | `7a08dc5cbdba57a6ef2a2fd2961acee9bf6e62cbb6ec10e90ab557566aa2f5a1`; Windows and Linux agreed for that build. Subsequent month-boundary and comprehensive input-digest fixes invalidate it as current acceptance |
| Application image | Actual amd64 image ID `sha256:2d3453ac08fc36d8f36d04bce410fe6f70b6e7bf810e9697e20ee9d41b948ef5`; UID/GID 10001, owned/writable static volume, verified read-only root mount, no new privileges and zero effective capabilities |
| PostgreSQL image | Actual amd64 image ID `sha256:4c54b8240f568bbe792bd817ba53eadd37c213aa64789e8648284e478b284efb`; user `postgres`, writable backup runtime directories, PostgreSQL 16.15 and signed package pgBackRest `2.60.0-1.pgdg13+1`; unused inherited `gosu` absent |
| Linux ASGI/static runtime | Real image collected static files and served exact CSS and 1,117,939-byte ECharts contents with no ASGI body chunk above 65,536 bytes; warnings were errors. Liveness 204, deliberately unavailable-database readiness 503. No SQL server or TLS transport was tested |
| Package-index controls | Hash-pinned/frozen installation through the explicitly supported HTTPS mirror; real Docker build rejects HTTP before pip runs. Build index environment does not leak into the runtime image |
| Actual image advisory scans | **BLOCKED:** application has **46 High** package findings; hardened PostgreSQL has **63 High and one Critical**. None has a published fixed version in the selected stable packages. Removing unused `gosu` eliminated its 26 inherited Go-standard-library findings; no finding was ignored |
| Supported-base comparison | Actual Debian Bookworm base scans also fail: Python base has 53 High/two Critical, PostgreSQL base 88 High/four Critical (including the inherited Go helper). Debian confirms acl/util-linux affect both supported releases. These are base-image probes, not accepted alternative application builds |
| Cleanup | Both owned guests and seed servers are stopped and their disposable keys/overlays removed. Actual image archives, scanner reports and public provenance are retained |

`artifacts/linux-image-build.json`, `linux-container-permissions.json`,
`linux-asgi-runtime.json`, `linux-postgres-image.txt` and
`trivy-linux-*-image.json` contain the evidence. Local image IDs are **not**
published registry manifest digests; no release manifest or successful readiness
attestation has been fabricated. The post-fix PostgreSQL/browser/coverage run
finished with **532 passed, one failed, one load deselected**. Its browser
failure was a first-of-month fixture assumption: November quality was asserted
on the default closed October week. The explicit-month browser correction and
frozen closed-week/current-month regression both pass (**245.56 seconds**).
That intermediate run was superseded by the historical complete 551-test run,
source-bound inventory, separate load and 2 November Alpine scans recorded above.
The newer 19 November results are recorded separately at the top.

## Evidence already obtained

The following pre-Linux baseline is historical and superseded, not current
acceptance of the source under repair.

| Evidence | Actual scope |
|---|---|
| PostgreSQL | Real PostgreSQL 16.15, UTC, disposable loopback validation cluster; no SQLite substitution |
| Schema | Main validation database migrations applied through `daylog.0006` (entry-removal audit trigger) and `scorecards.0003` (nullable snapshot-state fields); no migration drift; deployment check clean, 221 files formatted and mypy 145 source modules pass |
| Historical full run | **519 passed**, zero failures/skips/warnings, one load test excluded, in **3,355.95 seconds**; then **one separate uninstrumented load test passed** in **254.14 seconds**. Overall branch-inclusive coverage **95.3055%**; every rules module and its repository has **100% statements/branches**, and all prescribed service bars pass. `artifacts/pytest.xml`, `coverage.json` and `load-run.txt` |
| Dependency lock | Current patched scanner lock: 158 registry packages / 2,142 hashes independently checked against canonical PyPI metadata; SHA-256 `ece8ed60b9ddee241de4f33266d01c5b2cfbe76c4f207bcea6a5cda55b8fafa3`. Scanner compatibility/audit must also pass; provenance alone is insufficient |
| Golden parity | 88 frozen engineer-weeks on 29 October 2026, custom Tuesday-Saturday team, seven negative controls |
| Browser | Real Firefox 159.0 / geckodriver 0.37.1; all ten SPEC 17.6 scenarios exercised across three tests: invitation and actual TOTP enrollment/reauthentication; F1 draft, counters, two case lines, over-16-hour rejection, return/resubmit/approve/read-only; leave decision and masked peer calendar; F8 publication; immediate CSAT; independent skill validation/coverage; analytics denials/scope; evidence/readiness/private panel; assistant draft and submitted-day refusal |
| ZAP | Fresh full-run ZAP 2.17.0 artifact: authenticated **185-URL console crawl**, read-only spider and passive analysis; **1,214 informational alerts**, all risk 0, no Low/Medium/High. Passive backlog drained within its independent bounded budget. Active scanning was disabled. Not an exhaustive security audit; the bounded crawl varies with navigation/timing |
| HTML | Fresh full-run Nu HTML Checker 26.10.12 accepted **78 rendered key pages plus one email document**, with no diagnostics, including populated analytics, snapshot/history, configuration and editor pages |
| Logical restore | Five backup-publication tests pass in the full run, including actual format-2 age encryption and PostgreSQL 16.15 dump/restore to a distinct empty fixture database, exact restored case/hours, interrupted publication, encryption failure and directory-flush controls. Temporary identities/databases removed. The earlier full-schema **68-table / 3.225-second** drill in `artifacts/logical-restore.json` is historical, not fresh WAL/PITR evidence |
| Typed UI | Shared readable labels; percentages one decimal, hours up to two decimals, integer counts, explicit blank metrics |
| Semgrep | OSS 1.183.0, seven repository-owned rules and seven passing rule tests; refreshed strict scan of **154 Python targets**, no findings/errors. Bandit selected-severity application/physical-verifier scan and full hash-pinned dependency audit including development dependencies also passed |
| Gitleaks | Source-verified 8.30.1, refreshed **14.03 MB** repository/deliverable scan, no leaks; `artifacts/gitleaks.json`. Excludes installed third-party tooling and reproducible caches, not application source or deliverables |
| Trivy | Source-verified 0.76.1, actual advisory database, 159 locked packages including dev dependencies: zero High/Critical vulnerabilities; **40 Dockerfile checks across two recipes** passed. Current policy cache was refreshed by Trivy; earlier embedded-policy fallback evidence is historical. `artifacts/trivy-filesystem.json`; not an image scan or Compose runtime validation |
| Finite role/privacy/CSRF inventory | **89 recursive URL leaves, 22 resource slugs, six roles, own/same/other scope, 20,491 recorded checks and 175 source-bound inventory test references**. Includes GET/HTMX/exports/bearer API, normal/config/admin aliases, status/tab/action/stale/forged-field/self-review/masking controls; **202 unsafe route/alias controls each with missing, invalid and valid CSRF tokens**. `artifacts/acceptance-inventory.json` passes the compiler |
| Portal interactions | Real Firefox day preview, counter/quarter-hour steppers and publication workflow; shared-rule leave count, quarterly-review banner and one-time optional notification offer have targeted integration evidence |
| Full-size performance | Fresh uninstrumented run: **200 engineers, 365 days, 52,200 daily logs and 104,400 time entries**. My day maximum **349.8 ms** (<500), submit maximum **163.4 ms** (<800), P1 uncached p95 **1,388.7 ms** (<1,500) / cached p95 **325.6 ms**, F5 all engineers **2.445 s** (<60), tick maximum **51.5 ms** (<2,000). `artifacts/performance.json`; development-host evidence only, not Linux/container acceptance |
| Portal calendar/navigation | Three-tap range selection, month navigation, native week boundary, keyboard date fields, own next-14-day shift/availability table, bounded log navigation and masked day roster have rule/integration and actual Firefox evidence |
| Console workflow expansion | Scoped M1 operational lists/charts; prescribed M2 views/search/sort/CSV; paginated review team/tabs/flags/clean selection, per-record skip messages and next-log navigation; deeper M4 profile/latest snapshots/open items/quality rows and shared masked schedule. Covered by the completed full baseline above |
| P2 presentation | Six core tiles, case/FCR and utilization trends, category donut, targeted level-KPI table, highlights/blockers and native/analytics-aware period navigation; actual mobile SVG rendering checked after fixing grid overflow |
| Retention | Current and historical personal-record versions expire at the configured retention boundary; old leavers' remaining domain records and audit versions are erased before pseudonymization, including already-pseudonymized leavers. Targeted cutoff, current-data preservation and idempotence tests pass |
| Offboarding/import safety | Atomic profile/account deactivation with immediate session revocation, protected minimum of two Ops, independent restoration, immutable account links and CSV rollback; latest import/offboarding/self-assessment/Nu batch: 18 passed |
| Planner/P8/skills | Actual planner views and editable HTMX grid, fill-from-defaults preservation, chart/publication history/CSV/explicit leave override; scoped P8 selection and period retention; explicit self-assessment radios/Undo and complete More navigation have targeted and real Firefox evidence |
| Genuine narrow viewports | Actual 360 px leave/skills/More/planner workflow and 390 px scorecard capture after isolated Firefox-chrome correction; earlier 500 px captures are not mobile acceptance evidence |
| Analytics expansion | P1 period/status/goal/comparison cards, engineer utilization, configured-colour six-week category stacks and eight-week backlog; P3 six summaries, share-shaded category matrix, Pareto and non-productive share; O3 validated URL filters, five cards, distinct engineer coverage, inclusive expiry/urgency, tier/track charts and retiring holders. Dedicated table CSVs, frozen golden parity, Nu and actual SVG/filter workflows pass; full coverage is recorded above |
| Cases and compliance | P4 seven summary metrics, negative-flow colouring, FCR/handle-time trends, engineer backlog/target chart and distinct flagged-category escalation cases/hours by workload; P7 eight summaries, selected-week compliance matrix, independent complete-week reminder/final-log chart, outstanding and productive-hour anomaly tables. Dedicated scoped CSVs; latest rules/integration/golden/Nu/Firefox batch: 77 passed. Channel message counts remain distinct from reminded engineer-days |
| Workforce analytics | Dedicated P5 date/availability filters, employment-aware staffing denominators, two summary cards, matrix, staffing/minimum SVG and independently filtered masked upcoming leave; P6 five summaries, validated heat map, coverage/minimum SVG, known-target development gaps and growth wishes. Every table has scoped formula-safe CSV; latest combined rules/integration/golden/Nu/Firefox batch: 81 passed |
| Expanded console | M1 configured colours/scoped links and chart CSVs; M3 typed metrics/state-specific reviews; M7 scoped search/sort/CSV, state-specific decisions and private-comment masking; M8 shared-rule summary cards and prescribed rating-list views; M9 native weekly/watch, quality/coaching presets, level-KPI columns, complete KPI record and version-checked/reauthenticated recompute; M10 holiday/reminder presets and IANA/weekday/role-scoped team pickers. Covered by the completed full baseline above |
| Calendar and Engineer 360 | M6 selected-day staffing/roster and HTMX cell editor preserve team/anchor and focus; M4 uses the independently protected matrix editor inline and paginates logs, skills, leave, coaching, both scorecard tables and both career tables without fixed truncation. Actual Firefox save/focus interactions and completed full baseline pass; broader manual accessibility remains unverified |
| Focused pure coverage | Broad PostgreSQL/unit/golden/Nu/Firefox batch: **169 passed**, pure rules **100% statements and branches** (1,181 statements / 310 branches). This focused report is `artifacts/focused-rules-coverage.json`, not overall application coverage; it precedes the newest Engineer 360/configuration-picker refinements |
| Lists and complete exports | General reference/personal lists now have native view links, validated choices and scoped filters. Generic resources and the public directory export all matching rows through queryset iterators; actual 5,001-row regressions prove the former silent cap is gone. The directory does not export contacts/account links |
| Audit values and aliases | Scoped old-to-new trigger snapshots, actual write-context actor precedence, page-boundary comparisons and retained deleted-entry history pass. Private reasons/notes and historic contacts are role-filtered. Ops audit has reauthentication, filters, 50-row pagination, complete CSV and row-history lookup. Generated resource/alias writes and denied history controls are complemented by authorized version/audit/stale-write tests and the finite action/status inventory |
| Non-owner SQL | A temporary NOLOGIN/non-superuser/non-owner role with production-equivalent DML privileges performed audited writes, independent review, shared repository/snapshot/F5 and queue operations; DDL was denied with SQLSTATE 42501. Role/grants cleaned. This is not a production login/TLS or Linux initialization test |
| Pure boundary | Engine **1.2.1** centralizes date/week/expiry ranges, due-day/escalation windows, leave horizons, working-status/hour normalization and runtime date clocks in pure functions. A source AST boundary guard with four negative controls permits only sample-fixture seed arithmetic outside rules. Future log approval is now rejected without mutation. Frozen KPI parity passes |
| Physical backup integration | Digest-selected PostgreSQL/pgBackRest recipe, encrypted synchronous two-repository WAL, five-minute archive/checks, daily/35-day and twelve-monthly-full retention; native TLS-verified S3 or explicitly mounted off-host POSIX overlays. Isolated restore uses new project/data volumes, socket-only paused replay and separate read-only credentials; S3 needs dedicated restricted egress. Physical readiness/alerts no longer accept logical timestamps. Metadata SQL passes actual PostgreSQL, and verifier/schema/commit/sentinel/image/RPO/RTO controls pass; **no OCI build or actual physical/WAL restore has run** |
| Authorized aliases | Ops create/update/audit/stale-write checks for eleven references; manager and Ops persisted updates for seven personal resources; immutable engineer associations, protected profile fields, coaching authorship and independent evidence acceptance. Ops-only, recent-reauthentication recompute is checked through normal/config/admin record aliases. `/console/skills` is the matrix; reference creation uses configuration/admin instead |
| Keyboard and contrast | Actual light/dark Firefox at 1366 and 360 px: six portal pages, skip-to-main focus, radio-arrow selection/Undo, no document-level overflow, rendered enabled HTML text >=4.5:1 and text-input boundaries >=3:1. Four narrow manager surfaces and keyboard-driven HTMX planner focus pass. SVG/chart text, disabled controls, assistive technologies and manual WCAG acceptance are not covered by this check |
| Calendar and jobs | **168 recorded checks** across Cairo Sun-Thu, Dublin Mon-Fri and custom Tue-Sat; every F1-F10 actually dispatched twice and executed through the PostgreSQL worker for each calendar. Includes configured channels/fallbacks, 60-80-second SMTP retry scheduling without duplicate successful push, thresholds, holidays, folds, quarter months, F7 lifecycle, F5/F6 dependency/noon fallback, F10 streaks, concurrent ticks/F1/reviewers and failure links. Actual F5 matches all **77 closed golden engineer-weeks**. Engine **1.2.1** retains frozen KPI parity |
| Make and readiness interfaces | Dev/sample/removal/vendor/CI-gated upgrade and idempotent startup-update contracts pass. Physical verifier is the prescribed restore-drill; logical restore is separately named. Own sent-test SMTP attestation rejects queued/cross-user/unconfirmed/stale-configuration records, with Ops reauthentication and audit. CI evidence is written only after full release success and bound to current deployment images. These are implementation controls, not live-inbox or Linux release proof |
| Historical/current-team scope | P1/P5/P6/P7 exclude inactive leavers by default and restore them with the switch; P2/P3/P4/P8 and M4 retain historical people. Five generated page-family regressions pass, preserving manager team scope; broader historical UX/manual acceptance remains distinct |

These are development-host observations, not proof of Linux images, production
privileges, production keys, PITR, live mail/push or WCAG conformance.
Browser notification assertions use the real PostgreSQL queue/worker and the
local test mail backend, not an external SMTP inbox or push device.
The portable Windows tools are validation-only and are not application dependencies.
The fixture restore key was temporary and destroyed, and the disposable restore
database was removed. It was **not a WAL/PITR drill**.

## Remaining concrete application and release bars

**The passing run above closes the enumerated locally executable acceptance,
not whole-SPEC or production acceptance.** Earlier 186/215/319/322-test results
are historical. The first refresh had 514 passes, two failures and two skips;
the second had 516 passes and three queue-isolation failures. Neither was
accepted. Stale Selenium navigation, shared ZAP time budgets, mismatched
PostgreSQL client majors and unmanaged test queue isolation were corrected
without skipping tests, suppressing warnings or weakening assertions.

- **The discovered pure date/status placement gap is closed in code.** The
  shared functions and boundary regression are separate evidence from coverage.
  This guard does not prove every possible business/status decision is correctly
  classified; preserve the SPEC rules-only invariant in future work.
- **Physical backup integration is supplied but not runtime-validated.** The
  pgBackRest recipe, fail-closed command, scheduler, health dependency and isolated
  PITR configuration and verification interfaces exist. Actual signed Debian
  and checksum-bound Alpine image builds and isolated runtime ownership checks
  have run. SQL-backed data/socket volume initialization, archive/check
  concurrency, independent-storage outage
  behavior, 35-day/twelve-month retention and measured PITR/RPO/RTO must run in
  the operator's Linux/OCI environment. Application backup alerts/readiness now
  use successful physical-agent timestamps; the logical timestamp remains separate.
- **The examined supported Caddy/proxy image fails its actual advisory gate.**
  The 27 November scan of Caddy 2.11.9 confirms two High findings, including
  the unpatched go-jose/v3 dependency. A supported, reviewed fixed image is
  required; clean source and app/backup scans do not waive this gate.
- The generated finite POST/action/status/tab/alias/CSRF and calendar/channel/job
  scenarios now pass with current-source full-run references. These are explicit
  finite controls, not every conceivable input/interleaving. Full independent
  keyboard/narrow-screen/assistive-technology acceptance remains; two-theme
  browser contrast checks do not certify WCAG.
- Optional LLM, chat and OIDC integrations remain unimplemented/default-off.
  Deterministic own-scope assistant tools and local SMTP/push queue behavior
  exist; live adapters/delivery are not implied.
- The six historical warnings are resolved without filters: URL form fields
  explicitly assume HTTPS and still reject HTTP; the synchronous ASGI iterator
  originated in WhiteNoise static FileResponse, not CSV. Static files now use
  bounded asynchronous reads with disconnect cleanup; complete CSV/subject JSON
  use bounded batches without row caps. The full run reports no warnings.
- Actual isolated Linux image builds/scans and five-overlay configuration
  syntax checks pass as described above. Full SQL-backed Compose deployment,
  published app/database/proxy manifests, production non-owner
  login/bootstrap/upgrade, production-like WAL/PITR, live domain/TLS/network
  allowlists/SMTP/push/device installation and a real pilot require the
  operator-owned environment. The native SQL role probe is already available
  and passing; do not label all privilege testing Linux-blocked.
- Manual WCAG 2.2 AA and privacy/ASVS acceptance remain unverified. Nu success,
  bounded passive ZAP and representative Firefox workflows do not certify them.

### Generated finite coverage and reproduction

`artifacts/acceptance-inventory.json` records routes, resources, role/scope/method
applicability, check counts, every required calendar scenario and successful
pytest references. The compiler accepts only a complete passing report for the
current source; failed, skipped, missing or source-stale evidence is rejected.
The latest accepted run and hashes are listed above.

- Methods recorded: **15,594 GET, 4,840 POST, 54 PUT and 3 DELETE** checks;
  unsupported operations are not represented as implemented CRUD.
- Global references have no engineer-object scope; missing own engineer profiles
  are explicitly tested, while account-owned actions still apply. The bearer
  scorecard API is read-only; undeclared PUT/PATCH/DELETE are not API features.
- Providers are controlled test transports, not live delivery. Linux/OCI,
  physical PITR, real devices/pilot and independent reviews are explicit
  exclusions, not passing combinations.

GNU Make is absent on this host, so `make ci` cannot execute here. Every locally
available Python/source/browser/scanner/inventory/load gate was run directly.
With verified portable browser tools on PATH, the full release runner still
fails closed for **docker and the official `zap-baseline.py` launcher**; the
actual authenticated Java ZAP check above passed. No release-success readiness
record or image-bound acceptance manifest was fabricated.

On 2 November the operator explicitly selected **no cloud spending; keep
deployment acceptance blocked**. No cloud resource has been created. Do not
provision the previously proposed Hetzner staging or independent backup storage
without new explicit authorization. Existing isolated Linux checks are not
substitutes for the blocked deployment/recovery/live/manual gates. Any future
tokens must remain outside the workspace and must not be pasted into chat or
included in deployment images.

### Historical implementation notes

- An earlier full suite passed **186 tests**, with **92.1685% branch-inclusive
  overall coverage** and every prescribed pure-rule/service coverage bar.
  This historical run includes offboarding/P8/planner/skills/import changes but predates the
  subsequent entry-number migration and P1/P3/O3/P4/P7 expansion. Its database boundary/workflow batch
  passed five tests. Later feature changes were covered by subsequent full runs;
  use the latest completed evidence table, not this historical baseline.
- The next load setup found a real six-digit PostgreSQL sequence-formatting
  collision above 999999. Migration `daylog.0005` preserves all digits without
  resetting the sequence or weakening uniqueness/integrity. The repaired load
  passed, then passed again on expanded analytics source with the timings above.
- The discovered top-level GET URL x role x object-scope matrix now passes;
  exhaustive POST/action/tab/resource-alias coverage is still incomplete.
  SPEC 17.6 browser workflows now have actual interaction coverage, but they
  do not replace exhaustive authorization or accessibility acceptance.
- The named M1/M3/M4/M6/M7/M8/M9/M10 console refinements above now have actual
  behavior rather than route-only placeholders. Full-source runs now pass;
  exhaustive action/alias and accessibility gates remain distinct.
  At this stage history exposed only event/version/actor metadata. The subsequent
  history implementation shows authorized old/new values with role masking.
  Untracked reference/snapshot tables explicitly label console-action history
  as incomplete field-level history instead of inventing past values.
- Analytics P1/P3/O3/P4/P5/P6/P7 now have actual page-specific
  calculation/presentation/export evidence, not just generic routes.
  P5/P6 no longer delegate to generic console calendars/matrices. Full-source
  coverage passes; broad action/alias checks and remaining accessibility need acceptance.
  P8 now has a scoped engineer picker
  and shared P2 presentation with preserved selection/period links. Scope-aware five-minute caching,
  transactional invalidation and authentication-cache isolation are implemented
  and have targeted tests.
- Source scanners were refreshed through the first console expansion:
  Semgrep seven negative controls / 149 source targets, Bandit, Gitleaks
  (5.67 MB), Trivy High/Critical and the full hash-pinned dependency audit passed.
  Trivy still uses its documented versioned embedded-policy fallback.
  Subsequent refinements received refreshed scans/load/bounded ZAP. See the
  current artifact scopes above; do not present this historical scan as current.
- Profile and CSV offboarding, self-assessment controls/Undo and mobile More
  navigation have targeted and full-suite implementation evidence. Exhaustive
  action-matrix and remaining narrow-screen acceptance are separate.
- F6 now has persisted structured HTML/text scorecard, leave, staffing-dip and
  skill-coverage tables, with targeted tests. N1/N2/N3/N6/N7 content and N5
  before/after staffing have also been expanded. Optional channel adapters and
  the remaining calendar/job combinations still need acceptance.
- The optional LLM and chat/OIDC integrations are not implemented. They remain
  default-off; deterministic own-scope assistant tools are implemented.
- WCAG 2.2 AA keyboard/contrast/manual acceptance remains unverified. Nu success
  and the corrected focus-obscuring editor panel are not full WCAG proof.
  The previous full-size development-host budgets passed; rerun after the new
  common reviewer-count context queries and expanded analytics; the new run
  passed. Repeat on the actual immutable Linux deployment before accepting
  production performance.
- Linux/Compose build, immutable images, image scanning,
  production non-owner login/bootstrap, continuous WAL archiving, 15-minute RPO, encrypted
  independent backup storage and monthly production-like PITR remain unverified.
- Real domain/certificate, outbound allowlist/firewall, SMTP inbox receipt,
  push-device delivery, mobile installation, two independent Ops Admins and a
  complete pilot week require operator-owned environments and decisions.

## Checklist implementation traceability

This table supplements SPEC 19 with implementation status, not a declaration
that a phase or production gate is accepted. **Implemented** means the named
behavior has code and targeted evidence; it does not waive the release bars
above. **Partial** identifies remaining application work. **Operator** requires
an actual deployment or live-channel check.

| Checklist ID | Implementation / evidence | Status or remaining work |
|---|---|---|
| GL-0 | `setup/management/commands/tsc_bootstrap.py`, PostgreSQL migrations, bootstrap integration tests | Implemented bootstrap; full release still gated |
| GL-0.1 | `compose.yaml`, readiness checks | Operator: staging from verified Linux images |
| GL-0.2 | Bootstrap invitation, `accounts/services.py`, browser invitation/TOTP test | Implemented; two production Ops accounts are an operator gate |
| GL-0.3 | Locked open-source stack, `THIRD-PARTY.md` | Implemented inventory; deployment costs operator-owned |
| GL-0.4 | `jobs/tasks.py`, configured sender/ops mailbox, local job tests | Implemented local behavior; live SMTP unverified |
| GL-0.5 | Sample generator/removal commands and production safeguards | Implemented, integration-tested |
| GL-1.1 | Bootstrap and deployment commands | Partial: bootstrap works; Linux deployment not executed here |
| GL-1.2 | Idempotent bootstrap and integration assertions | Implemented |
| GL-1.3 | `tsc_bootstrap --update`, migrations | Partial: upgrade commands exist; production-like image upgrade/rollback unverified |
| GL-2.1 | `/my`, responsive layout, manifest/service worker, Firefox mobile screenshot | Partial: real-device mobile installation and full accessibility acceptance remain; offline logging is explicitly out of v1 scope |
| GL-2.2 | Server pagination, scoped projections, actual 200-engineer/year timing fixture | Development-host budgets pass; production Linux measurement pending |
| GL-2.3 | Pure `rules/`, golden dataset and negative controls | Shared KPI parity and coverage pass; known date/working-status placement gap closed with source boundary guard; F10 effective team thresholds also use the shared pure resolver |
| GL-2.4 | Portal, leave calendar/14-day schedule, live previews/steppers, home states, period navigation, explicit skills/Undo and More navigation | Partial: full mobile/accessibility acceptance |
| GL-2.5 | Dated log routes, F1 draft opened in Firefox | Implemented |
| GL-2.6 | Makefile and fail-closed release gates | Operator: complete release run not passed |
| GL-2.7 | Invite roles and account-link acceptance, real enrollment test | Implemented local account lifecycle |
| GL-2.8 | Notification relative links resolved from `APP_BASE_URL` | Implemented; real domain/channel verification pending |
| GL-2.9 | Legacy studio field naming | Not applicable |
| GL-3.1 | Local approvals, notification outbox, channel administration | Partial: live SMTP/push and optional chat adapters |
| GL-3.2 | External environment configuration, derived application links | Implemented configuration; operator supplies real values |
| GL-3.3 | Job configuration/readiness prerequisites | Finite three-calendar/channel/job scenarios pass; live-provider/deployment readiness remains |
| GL-4.1 | `accounts/policy.py`, invitation roles | Finite generated role/action matrix passes; optional OIDC absent/default-off |
| GL-4.2 | Engineer account links and readiness checks | Generated role/scope/link and forged-ownership controls pass |
| GL-4.3 | Engineer records, CSV import, email-linked invitations, validated list views/filters | Local authorized/denied/alias controls pass; independent accessibility remains |
| GL-4.4 | Team records, IANA/weekday/role-scoped pickers and validated list filters | Local controls and pure-boundary guard pass; deployment acceptance remains |
| GL-4.5 | My skills, real validation matrix, F9 notifications | Implemented targeted self-rating/coverage/job behavior |
| GL-5.1 | Calendar navigation, masked staffing/roster panel, HTMX calendar/planner editors, heat map and independent selected-cell validation | Implemented interactions; full keyboard/accessibility acceptance pending |
| GL-5.2 | O2 filters, evidence decisions, quarter records and panel packs | Implemented tested workflow; remaining full UX acceptance |
| GL-5.3 | Engineer career/depth fields and permission-specific editing | Engineer 360 tabs/editors and finite controls pass; independent UX/accessibility review remains |
| GL-6.1 | Dedicated P1/P3/O3/P4/P5/P6/P7 dashboards; scoped shared P2/P8; golden comparisons | Page-specific calculations/charts/tables/exports and finite matrix pass; independent accessibility remains |
| GL-6.2 | Data-as-of timestamp and five-minute scoped cache | Implemented, invalidation/isolation tests |
| GL-6.3 | Scoped queries, exact browser analytics denials | Recursive finite page/HTMX/table-export role/scope matrix passes |
| GL-6.4 | Role policy and resource scoping | Finite resource/alias/action/state matrix passes; not an independent ASVS review |
| GL-6.5 | Engineer Analytics tab, scoped P8 picker, shared P2 presentation and selection-preserving period links | Full/browser/finite page-family controls pass; independent accessibility remains |
| GL-6.6 | Structured F6 digest and internal navigation links | Nu, template/link and three-calendar job checks pass; live receipt remains |
| GL-7.1 | Own-scope deterministic assistant, signed previews, draft-only service | Partial: tools/browser guardrails pass; optional LLM adapter not implemented |
| GL-8.1 | F2/N1 team-local scheduling and reminders | Implemented local job behavior; live delivery pending |
| GL-8.2 | F3 catch-up and manager escalation | Implemented local simulations; live delivery pending |
| GL-8.3 | IANA Sun-Thu/Mon-Fri/custom calendars, properties/golden tests | Implemented |
| GL-8.4 | Reference team targets and rule-based status thresholds | Implemented, golden tests |
| GL-8.5 | Engineer-role-team target precedence | Implemented, golden tests |
| GL-8.6 | Unique monthly quality, latest eligible three-month value, real browser update | Implemented |
| GL-8.7 | F10 thresholds and private alert behavior | Implemented local job tests; pilot acceptance pending |
| GL-8.8 | F7 approver fallback, expiry state and decision service | Implemented targeted jobs/services/browser behavior |
| GL-8.9 | Backfill enforcement and configuration | Implemented service boundary tests |
| GL-8.10 | Leaver-aware rules, current-page switch and five cross-page/historical regressions | Implemented default/switch/historical scope; broader historical UX/accessibility acceptance remains |
| GL-8.11 | Editable ladder, pure readiness, evidence/panel tests | Implemented |
| GL-9.1 | Real F1 task creates draft; Firefox edits it | Implemented |
| GL-9.2 | F2 deep links, reminder records, scoped last-seven-day/type/channel/result management views | Implemented and full-source baseline passes; live delivery remains unverified |
| GL-9.3 | Real return/comment/resubmit/approve/read-only browser workflow | Implemented |
| GL-9.4 | Real queued F7 worker, notice, approval and Leave approval schedule source | Implemented local workflow; live-channel timing pending |
| GL-9.5 | Browser publishes team week; real worker creates N7 for every active linked engineer | Implemented local workflow |
| GL-9.6 | Console quality entry immediately visible in My scorecard in Firefox | Implemented |
| GL-9.7 | F5/F6/F10 scheduler slots, snapshots and local simulations | Finite three-calendar scenarios and real worker checks pass; complete live pilot week pending |
| GL-9.8 | Live analytics scope checked in Firefox and golden parity tests | Finite analytics role/scope/export matrix passes; independent UX/accessibility remains |
| GL-9.9 | Persisted error ID, sanitized failure diagnostics and ops email attempt | Implemented local tests; live mailbox receipt pending |
| GL-10.1 | Production bootstrap without fixtures and deployment runbook | Operator: real immutable images, privacy approval and release gates |
| GL-10.2 | Single application image replaces legacy package export | Not applicable |
| GL-10.3 | `tsc_reference export/import` | Implemented command/integration behavior |
| GL-10.4 | Preserve edited reference rows; production sample-data refusal | Implemented bootstrap tests |
| GL-T | PostgreSQL, golden, service, browser, scanner, Nu and bounded ZAP checks | Fresh full run, finite inventory, coverage and separate load pass; independent accessibility/ASVS and actual Linux/PITR/live-provider gates remain |
| GL-L | Production pilot and live-channel checklist | Operator: not verified by local tests |

## Reproducible checks

Use the isolated PostgreSQL test database, an external secret and the verified
browser/Java tools. Configure `FIREFOX_BINARY`, `GECKODRIVER_BINARY`,
`ZAP_TOOLING_BASE`, `JAVA_BINARY` and `NU_VALIDATOR_CLASSPATH`. Never copy
validation credentials, browser profiles or private keys into the project.

```sh
uv sync --frozen --all-groups
uv run --frozen python manage.py migrate --noinput
uv run --frozen python manage.py collectstatic --noinput
uv run --frozen pytest -m "not load" --cov=teamscorecard --cov-report=json:artifacts/coverage.json --junitxml=artifacts/pytest.xml
uv run --frozen python scripts/check_coverage.py
uv run --frozen python -m scripts.check_acceptance_inventory
uv run --frozen pytest -m load
uv run --frozen python manage.py check --deploy --fail-level WARNING
uv run --frozen python manage.py makemigrations --check --dry-run
uv run --frozen python scripts/vendor.py --verify
```

`make ci` is the Linux release workflow. Missing tools or evidence fail closed.
`scripts/release_gates.py` requires digest-pinned images and current,
hash-verified evidence for accessibility, Nu HTML, performance, first live week
and WAL restore; it no longer has an unconditional placeholder failure.
An evidence manifest is not permission to invent successful results.

## Production launch sequence

Supply separate, non-repository production configuration using `.env.example`.
Use an explicit domain, TLS, SMTP, external MFA keys and digest-pinned images.
Run schema/bootstrap with the owner connection and serve the app/worker with
the restricted runtime role. Bootstrap without sample data. Invite a second
Ops Admin, enrol independent factors and confirm every default. Obtain privacy
approval; prove channels, backup/PITR and all acceptance bars; then enable jobs
in controlled order. Keep the staging rollback image and an independently
verified restore point. Detailed commands: README.md and OPERATIONS.md.
