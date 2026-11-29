# Implementation decisions

## 2026-11-27 - Project only scoped inputs for aggregate analytics

Keep ModelChoiceField validation on the same authorized queryset. Its label
read needs only the engineer's identifier and name. Report requests load the
minimum engineer and team scoring fields without joining user accounts. Where
the existing authorized choices and result rows coincide, use those rows for
the native select instead of repeating the query. A filtered result never
narrows the set of choices or broadens authorization.

Reuse the repository's contiguous day facts by slicing the exact period before
calling the existing pure evaluator, without changing quality lookback or
target semantics. Keep previous failures and the new unchanged-budget pass;
do not infer production readiness from the native result.

## 2026-11-27 - Reduce latency without changing the workload

Compile only static template source for My Day and the analytics workspace at
Django startup. This moves one-time work outside the first request in the
running service; it neither renders a synthetic request nor warms private data,
database state or analytics results. Use one fact date range and one estimate per
working day. Reuse the results of only matching report periods, and compute
optional time breakdowns only when rendered or exported. Do not change rounding,
scope/filter options, date bounds presented to the user, or exported rows.

The unchanged full-size load clears My Day on all three latency sources.
Uncached P1 remains above 1.5 seconds. Keep every attempt, preserve all timing
thresholds, and do not add a second result cache or drop visible inputs to
obtain a favorable measurement.

## 2026-11-27 - Preserve pre-repair latency evidence

The full 200-engineer benchmark missed both the first My Day and the uncached
P1 limits on two unchanged runs. Preserve both measurements. The bounded
diagnostic found a material first-render cost and repeated analytics compute;
the measured request-local score reuse kept results equal but did not deliver
a robust budget improvement or change the My Day path. Do not ship the
prototype alone, select a favorable measurement, prewarm the benchmark or
relax its limits. The pre-repair correctness and Linux image evidence stays
bound to the source on which each check ran.

## 2026-11-26 - Patch the Semgrep glob dependency

The refreshed strict dependency audit reported CVE-2026-132276 in
`wcmatch` 8.5.2. The latest official Semgrep 1.187.0 metadata still requires
the 8.x series. Pin the existing development-only transitive dependency to
the fixed `wcmatch` 11.2 through the repository's uv overrides. Keep the
existing Semgrep release and rules: its inclusion/exclusion checks, all seven
rule controls and the actual strict scan passed with the fixed package.
Only this resolved package changed. The runtime dependency export contains
neither Semgrep nor `wcmatch`.

Verified all 2,142 locked artifact hashes and 2,136 recorded sizes across 158
registry packages against canonical PyPI metadata; none of the artifacts
are yanked. Lock SHA-256:
`889e0794ddb430b5bfcbcfa4d92751e3f38732d28c3bd646d975d8b330c7dd84`.
No advisory or scan rule was excluded. Revisit the override when Semgrep's
published requirements allow the fixed release.

## 2026-11-26 - Implement the Navigator design in the private workspace

Use the prototype as a visual reference only. Team ScoreCard keeps Django
templates, same-origin HTMX, the scoped view and policy layer, the existing
PostgreSQL schema, and the rules engine. Sidebar visibility follows the
existing role and profile checks but is not an authorization check. The only
browser-stored preference added is whether to minimize the rail. The allauth
layout renders its own content and extra-body blocks, including the existing
passkey form and same-origin scripts, without altering CSP, MFA or sessions.
On mobile, navigation occupies its own row so it cannot cover form controls in
the scrolling workspace.

The five-role directory query tests caught a regression in the shared shell:
loading the engineer relation to test its existence selected private email and
capacity columns. The shell now uses a database existence check. No private
profile fields are fetched for navigation, and the original field-minimal
directory projections and role tests remain intact.

The actual invitation workflow exposed a second session-rotation race. A late
service-worker request with the old session key could send a cookie deletion
after MFA issued a new cookie, even though the request did not save session
data. Public assets now ignore incoming session state and never set or clear
the session cookie. Account and protected routes retain Django's normal cookie
handling and all MFA, idle, absolute and revocation controls.

The schedule colour and O/R/NA codes are display labels for existing rules
outputs, not new staffing logic. Leave requests use the existing server form
and date picker, with no arbitrary attachments or inferred entitlement
balances. The personal growth page selects at most 20 notes, limited to the
signed-in engineer and explicitly marked shared. The existing subject-access
export supplies the full shared history. No new dependency, role, database
migration or publication is needed.

## 2026-11-19 - Refresh inherited Alpine runtime security packages

Fresh actual-image advisory scans invalidate the earlier clean-image results:
the preserved application has 16 High findings in krb5-libs and the backup
image has 19 High findings including libxslt. Even the current official Python
Alpine image inherits the affected Kerberos package. The supported Alpine 3.24
signed repository supplies krb5-libs 1.22.3-r0 and libxslt 1.1.43-r4. Upgrade
inherited runtime packages within the base's configured stable repositories
before adding runtime libraries. Preserve signature verification, nonroot
execution and fail-closed image scans; do not use edge packages or exemptions.
This adds no application dependency. Actual rebuilt-image and runtime evidence
is required; the earlier functional/source-bound run is not current acceptance
of these changed recipes.

The refreshed full run also exposed an unfrozen fixture clock: the reminder
permission test inserts 29 October rows but uses the default last-seven-days
view. Freeze that test on its explicit fixture date, as the other dated
acceptance scenarios do. Keep the production date filter and every scope,
read-only and forged-write assertion unchanged. The interrupted run is not
accepted full-run evidence.

The actual isolated rebuild then exceeded uv's 60-second default bytecode
compilation timeout under software emulation. Keep bytecode compilation
enabled and use uv's documented bounded 600-second compilation timeout in the
builder only. Do not change application request/test timeouts, hash checks,
TLS verification or runtime environment. Rebuild and refresh source-bound
acceptance after this build-input change.

The latest supported Caddy release is now 2.11.9. Its actual Alpine image scan
still fails with two High findings: go-jose/v3.0.5 has no published fixed v3,
and x/net v0.60.0 requires v0.62.0. Do not waive these findings or substitute
module-list inspection for an actual image scan.

The refreshed full run then failed in actual ZAP startup. A live Java thread
dump identifies `ExtensionAutoUpdate.waitForDownloadInstalls`, not an
application vulnerability or exhausted passive queue. The helper used
unrecognized `autoupdate.*` keys. ZAP 2.17.0's official
`OptionsParamCheckForUpdates` defines `start.checkForUpdates`,
`start.downloadNewRelease`, `start.checkAddonUpdates`,
`start.installAddonUpdates` and `start.installScannerRules`. Use those real
keys to retain the intended fixed verified-tool baseline instead of silently
downloading/installing add-ons during a scan. Keep all installed passive rules,
the startup/spider/passive timeouts and the Medium/High failure threshold
unchanged. Interrupted/failed runs do not establish acceptance.

The next full run exposed an actual concurrent-session race during real Firefox
TOTP enrollment. `AccessGate` updated `tsc_seen` even for public PWA/health
requests; an overlapping `/sw.js` request could save its older whole session
after the activation page saved the enrollment secret. A deterministic
two-session regression reproduces the lost secret before the fix. Keep the
exact public assets/health endpoints session-neutral, including not extending
idle activity. Account and protected routes still enforce idle, absolute and
security-version limits; explicit negative controls preserve those checks.
Do not widen TOTP tolerances, retry invalid codes or bypass MFA. Actual browser
enrollment passes after the fix. This application image input change requires a
new actual Make application build, runtime probe, image scan and complete
source-bound acceptance; earlier image parity cannot attest to the new code.

The first separate native full-size load measurement failed P1 uncached p95
(2,333.688 ms versus the unchanged 1,500 ms budget). Preserve its report,
profile and JUnit rather than reclassifying it as a pass. An independent
unchanged confirmation passed at 1,296.240 ms, with the same 200 engineers,
52,200 logs, 104,400 entries, sample counts and assertions. No specific external
cause of the timing variation is proven. Report both measurements and keep
actual immutable Linux deployment performance outstanding; a passing local
confirmation is not a stable production-latency guarantee.

## 2026-11-02 - No cloud spending; deployment acceptance stays blocked

The operator explicitly selected no cloud spending for the proposed Germany
staging and independent backup-storage acceptance work. Do not provision
billable resources or infer a spending allowance from earlier staging
authorization. Preserve the completed isolated Linux and local acceptance
evidence, but leave real deployment, independent physical recovery and live
provider/manual gates blocked. Do not issue release-success evidence or waive
the failing supported-proxy advisory gate.

## 2026-11-01 - Disposable Linux validation and POSIX shell bytes

Use an isolated, software-emulated Debian 13 guest to attempt Linux OCI checks
without cloud credentials, spending or installing a shared host service.
Portable QEMU 11.1.3 and its 159 runtime packages were verified against the
official MSYS2 HTTPS repository SHA-256 metadata; the generic Debian image
matched its official HTTPS SHA-512 manifest. These are optional validation
tools, not application dependencies or required production infrastructure.
The guest receives only an explicitly selected source archive and a disposable
SSH public key; no parent database credentials or real employee data are copied.
Do not start a second PostgreSQL validation server.

Actual Linux shell execution exposed CRLF endings in the three shipped
deployment scripts. Keep their content unchanged but store POSIX LF bytes.
A byte-level regression checks every shipped deployment shell script, including
its shebang and final newline; textual YAML or smoke tests alone cannot prove
executable shell portability. The previous source-bound acceptance is superseded
by this change and must be regenerated after the source settles. An emulated
Linux build/permission result is not cloud performance, independent storage,
real WAL/PITR or live-provider/operator acceptance.

The first OCI build hit the same files.pythonhosted.org TLS handshake failure
as the native validation network. A real container probe confirmed that the
existing verified Tsinghua mirror installs the unchanged hash-pinned tooling
and frozen application lock successfully. Expose a build-only public index
choice for both pip and uv; the default remains canonical PyPI. Reject all but
the two exact supported HTTPS URLs, including credentials/query/fragment/HTTP
inputs. No TLS bypass, dependency change or secret-bearing build argument is
introduced. Include the guard and hashed CI tooling requirements in the source
digest and CI lint/security scans so acceptance cannot omit build-time inputs.
The root launcher and Docker context exclusions are also included alongside
the Dockerfile, Makefile, lock and copied source inputs.

Actual OCI scans found unfixed High vulnerabilities in the current Debian 13
runtime packages, despite clean application dependency and filesystem scans.
Debian's security tracker also identifies the relevant acl and util-linux
issues in Bookworm; switching supported Debian releases is not an established
fix. Release remains blocked without exceptions or `--ignore-unfixed`.
The PostgreSQL image also inherited an obsolete Go-built `gosu` privilege
helper with fixable standard-library findings. Remove that unused binary:
the image and every supplied database/backup/restore service already run as
`postgres`, so their supported entrypoint does not invoke root privilege
switching. Do not mix Debian unstable packages or remove essential runtime
libraries to conceal the remaining advisory failures.
Vendor confirmation:
https://security-tracker.debian.org/tracker/CVE-2026-54369 and
https://security-tracker.debian.org/tracker/CVE-2026-78410.

The narrower stable Alpine probe finds no High/Critical Python-base issues and
only the removable inherited `gosu` issues in its PostgreSQL base. Prototype
latest pgBackRest 2.60.0 from its checksum-bound, MIT-licensed upstream source
instead of downgrading to Alpine's signed 2.58 package: 2.60 adds fail-closed
restore/page-checksum behavior that must not be weakened. GCC/build-base,
Meson, Ninja, pkgconf, MIT-licensed PyYAML and development headers are builder-only dependencies
for that already-approved backup program, never a frontend or runtime compiler
toolchain. Prototype images are not release acceptance or committed support.

The first post-hardening full run had 532 passes and one real-Firefox failure:
on 1 November the workflow entered November quality but asserted it on the
default last-closed October week. Preserve the shared-rule period behavior;
select the saved quality record's month explicitly in the browser assertion.
A frozen first-of-month integration regression proves the October default
remains independent and November changes are immediately visible, without
filtering warnings, skipping tests or substituting the latest month globally.

Remove the acceptance digest's extension allowlist: it omitted the PostgreSQL
recipe, physical-backup configuration examples, SVG and vendored checksum
assets, and binary build inputs. Hash every regular file in the selected source,
test, script, deployment and CI trees except generated Python caches; keep the
case-sensitive relative-path order on both platforms. Reject symbolic source
inputs before reading their targets. Seven negative controls first demonstrated
these omissions and unsafe linked-input reads.

Frame each source file with its relative path and fixed-size SHA-256 content
digest, not raw NUL-delimited bytes. A further failing negative control proved
that the former encoding could hide removal of a second file by embedding its
framing and bytes into the first binary input without changing the combined
digest. Fixed-size content digests remove that ambiguity; directory-link and
generated-bytecode controls also pass independently.

Persist the proven Alpine alternative without replacing the signed Debian
recipe: `make build-database-alpine` compiles the checksum-bound vendored MIT
pgBackRest 2.60.0 source offline in a separate stage. Actual prototype archives
scan with zero High/Critical findings, no ignored advisories; the backup image
runs PostgreSQL 16.15/pgBackRest 2.60.0 as UID/GID 70 with checksum errors enabled
by default and no compiler/Meson/Ninja or inherited gosu. The app keeps UID/GID
10001 on both declared base families and fails explicitly for unsupported
bases. Add the canonical verified uv x86_64 musllinux wheel hash to the existing
pin; no application dependency or lock changes. Timezone data and previously
declared compiler/build-helper dependencies are signed distribution packages.
Prototype scans are not source-bound final builds or exhaustive C-program
advisory coverage; final actual Make builds and acceptance still need refresh.

Use the conventional single-suffix name `deploy/Dockerfile.alpine`: the actual
Trivy detector skipped `Dockerfile.postgres.alpine` entirely, while an identical
`Dockerfile.alpine` probe produced 20 passing checks. Correct the build/test
references, rather than accept a passing report that omitted the new recipe.
Restart the in-progress full run and source-bound Linux gates after the rename;
the interrupted run is not acceptance.

Classify, rather than hide, the ten Gitleaks metadata false positives: every
match is the exact public CPython release-signing fingerprint recorded as
`GPG_KEY` by official Python images, independently verified against the official
3.12 Alpine Dockerfile. Keep complete raw image reports and all vulnerability
diagnostics. A conjunctive metadata-path/exact-match control applies only to
that public identifier; source occurrences, other values and API credentials
remain detected. Four failing-first controls verify the scope, and actual
scanner negative controls must still find generated unused credential fixtures.
This is not an advisory exemption, assertion waiver or credentials allowlist.
Restart complete acceptance after this scanner configuration change.

Target the fingerprint control to the `generic-api-key` rule explicitly.
Actual native negative controls showed that a global path allowlist can skip
an entire file before content conjunction is evaluated, despite the parsed
`AND` field. Reject that configuration; rule-local targeting preserves
conjunctive path/exact-public-value matching. In the real raw-image layout,
all four fixtures trigger before classification and exactly the three
source/credential controls still trigger afterwards. Compact unrelated JSON
was not a representative negative control and is not counted as proof.
Sort source paths by their case-sensitive relative POSIX strings, not the host
Path object's ordering: Windows and Linux otherwise disagree when uppercase
and lowercase build/license filenames coexist. A negative regression proves
the identical ordering and that both CI code and tooling-file changes alter
the digest.

## 2026-10-31 - Recursive finite acceptance and bounded ASGI responses

Resume the preserved application rather than treating the restarted folder
registration as a new project. The acceptance inventory recursively discovers
application, allauth and Ninja URL leaves, expands every registered resource
through normal/configuration/administration aliases, and records explicit
role/scope/status/action/tab/export/HTMX controls with their successful pytest
references. Unlinked engineer scopes and undeclared HTTP operations are labelled
inapplicable rather than counted as implemented CRUD. The compiler rejects
stale source digests, failed or absent full-run references, missing role controls,
and any omitted finite job scenario, not merely missing top-level GET routes
or one example per job.

CSRF controls distinguish a valid-token request rejected by the application
from rejection by CSRF middleware itself. Missing and invalid tokens must reach
the actual CSRF failure view; valid tokens must not. This avoids treating an
independent authorization 403 as a CSRF failure or accepting an unproven positive
control. Mutation checks use rollback-isolated transactions and assert persisted
ownership, versions and protected fields. Job acceptance includes actual
PostgreSQL queue dispatch, duplicate execution and scheduled SMTP retries in
addition to frozen-clock direct execution and concurrent database connections.
Push-provider successes/failures remain controlled test transports, not live
Web Push delivery evidence.

The synchronous ASGI iterator warning originated in WhiteNoise's static
FileResponse, not the earlier buffered CSV response. Preserve WhiteNoise's
file selection, compression, validators, range and response headers, but read
ASGI files asynchronously in existing bounded blocks using the prescribed
stack's asgiref bridge. File response resource closers remain intact. CSV and
subject-access JSON also now iterate authorized querysets without filling an
unbounded result cache; their ASGI adapter fetches at most 128 chunks or about
64 KiB per batch (a single row can exceed that byte boundary). Complete exports,
formula escaping, audit records and disconnect cleanup remain required.
Explicit URL form-field callbacks default to HTTPS; model validators still
reject HTTP links. No deprecated global transition setting or dependency was
added, and no warning filter suppresses application warnings.

The first refreshed full run found a navigation-race in a Selenium text poll
and a ZAP passive backlog timeout. Use Selenium's locator-based, stale-aware
exact-text condition across page replacement; retain the same expected text
and persisted review assertions. Give passive processing its own bounded
300-second budget after the separately bounded read-only spider, rather than
consuming only the remainder of the spider's deadline. Reports still require
the passive queue to be empty and no Medium/High alerts; active scanning remains
off and this is not an exhaustive ASVS assessment. Available native backup
tools must be discoverable in validation PATH. Missing tools fail tests instead
of skipping, and the full-run inventory compiler rejects any skipped test.
The real-queue tests also isolate Procrastinate's unmanaged tables before and
after each database test, explicitly restricted to pytest's test database.
Django's normal transactional flush does not clear those tables; counting
unrelated leftover jobs or letting a worker consume deleted fixtures is not
valid queue acceptance. No application queue or operator database is cleared.

## 2026-10-31 - Complete exports, scoped audit values and acceptance scope

Resource and directory CSV exports must not silently stop at 5,000 rows.
Iterate the complete authorized/filter-matched queryset; actual 5,001-row
regressions prove output completeness, while the directory continues to omit
contact/account fields. General list views retain their previous all-record
default where SPEC does not prescribe a narrower default, and add explicit
active/inactive choices, native view links and validated scoped filters.

Audited records expose permitted old-to-new snapshot values, not just version
metadata. Fetch the adjacent older snapshot across pagination boundaries.
Use the actual pghistory write-context actor ahead of a potentially stale
`updated_by` field. Private reasons/notes and historical contact/account fields
remain role-filtered; untracked tables explicitly identify their action-only
history. Time-entry removal now has an explicit delete tracker (`daylog.0006`);
retained entry history is restricted to the already authorized parent day,
including after the current entry is gone. Retention deletes domain records
before their event history, so new delete snapshots do not outlive erasure.

The current native baseline is 229 passing non-load tests, a separate passing
200-engineer/year load test, 93.1717% overall coverage and all prescribed
pure-module/service bars. Scanners are local-only and the dependency lock is
unchanged. These observations do not waive the newly inventoried pure-boundary
gaps: business date preparation/backfill/leave limits and schedule working-status
derivation still occur outside rules. Coverage of existing pure modules is not
proof that every business calculation belongs to them.

The supplied Compose database has no WAL archiving or physical-backup service
configured. Logical backup/restore evidence must not be called PITR or RPO
compliance. An operator-managed pgBackRest or equivalent integration still needs
configuration, independent storage/retention, monitoring and actual validation.

## 2026-10-30 - Contract and defaults

SPEC.md sections 1 and 13 are authoritative over generic installed UI skills.
Use Appendix C colours and its non-proprietary system font stack; no frontend
build pipeline. The complete supplied contracts are retained under docs/contracts.

Use Python 3.12 and the maintained Django 5.2 LTS branch (latest patch resolved
in uv.lock); the host's Python cannot run newer Django branches requiring 3.13.
All dependencies are locked with distribution hashes in uv.lock.

Accept section 21's reversible defaults: harmonised holidays, category flags,
multiple case lines, current-team historical calculations, masked leadership
leave, private panel packs, Ops access to coaching, default-off assistant/chat.
Hosting/domain/SMTP/storage and employee privacy approval remain operator-owned;
no credentials or real employee data are invented.

An explicit schedule row wins even on a holiday, per section 6.1. Holidays only
remove capacity when no explicit working schedule overrides the calendar.
Training leave keeps capacity but removes case staffing.

Application code, images and operational scripts are portable Linux-first.
Local Windows tooling, if obtained, is validation-only, not an application
dependency. PostgreSQL is mandatory in every environment, including tests.

All roles start with no implicit superuser bypass. Ops must enrol two
independent primary authenticators; recovery codes do not count as a second
factor. Reauthentication and MFA enrollment are permitted before the data gate.

## Dependency purposes

Django, allauth, Ninja, pghistory, psycopg, Procrastinate, Uvicorn, WhiteNoise,
pywebpush, httpx and python-json-logger are the prescribed application stack.
argon2-cffi implements prescribed Argon2id hashing; tzdata supplies IANA data
consistently when the host lacks a zoneinfo database. Hatchling builds the
Python package; test and scanner dependencies implement section 17 gates.

Semgrep OSS 1.183.0 is a development-only, LGPL-2.1-licensed scanner required by
section 17. Its official Python 3.12 Windows wheel permits local validation
without an OS installation. Run repository-owned rules with metrics and version
checks disabled; no cloud configuration, code upload or hosted CI is used.
Adding this scanner changes uv.lock; the preceding 122-package canonical hash
verification does not cover the new lock until independently repeated.

The latest upstream scanner pins vulnerable development dependencies:
MCP 1.29.0 (CVE-2026-59951, CVE-2026-116684/5/6) and OpenTelemetry API
1.37.0 (CVE-2026-114603). Do not suppress these audit findings. Explicit uv
overrides select patched MCP 1.30.0 within the same major and the coherent
OpenTelemetry 1.45.2 / instrumentation 0.66b2 release cohort. These overrides
apply only to the development scanner tree, not application dependencies.
Keep local rule negative controls, strict source scan and dependency audit as
compatibility/security gates. Cloud, MCP-server and telemetry-export modes are
not enabled or covered by those local-only scanner checks.

No phase is accepted merely because its files exist. Actual command evidence,
unmet coverage thresholds, unavailable scanners and operator checks are recorded
in docs/GO-LIVE.md. Missing release tools fail CI; they never silently skip.

## Verified downloads and subsequent implementation decisions

The canonical artifact host failed TLS on the validation network. The temporary
download route was `https://pypi.tuna.tsinghua.edu.cn/simple/`, with certificate
verification enabled. No insecure TLS override was used. All 122 registry
packages and 2,001 locked artifact hashes were independently compared with
canonical PyPI JSON metadata. The unchanged lock SHA-256 is
`9c96a488f5935734fb358a8b909be6de5bf15a45beabe65a1932ffb2b556f6e3`.
This is the historical pre-scanner lock, not the current release lock.
After adding Semgrep, independent canonical verification passed for all
158 registry packages and 2,142 artifact hashes. After the patched scanner
dependency overrides, independent verification was repeated for every package
and artifact. The 19 November lock SHA-256 was
`ece8ed60b9ddee241de4f33266d01c5b2cfbe76c4f207bcea6a5cda55b8fafa3`.
Any future lock change requires repeating that verification. The scanner's
Windows-only transitive tooling is development validation only and is not
installed in the Linux application image.

Use the PostgreSQL shared cache for allauth rate limiting and TOTP replay
protection across workers. MFA secrets are encrypted through the allauth
adapter using operator-supplied rotating Fernet keys; production must not use
the development-only derived key. Recovery codes do not satisfy the primary
factor minimum. Only actual allauth reauthentication events satisfy the
ten-minute administrative gate.

Central ratios round to six decimal places, matching persisted snapshot
precision. Display formatting is separate and never changes the underlying
KPI values. Signed assistant previews carry the expected draft version, so
confirmation cannot overwrite a concurrently edited draft.

CSP has no unsafe-inline or unsafe-eval exception, including style attributes.
The real Firefox workflow verifies SVG chart dimensions under that policy.
Push requests disallow redirects, non-443 ports, IP literals and local
hostnames; the deployment must also enforce its approved outbound network
destinations. An outbox queue result is labelled queued, never delivered.

CSV previews are private to the initiating administrator, bounded to 5,000
rows / 2 MiB and applied atomically only once. Changes after preview require
another preview. Approved-leave schedule overrides require explicit confirmation.
Housekeeping starts disabled, has a persistent run trace, and uses the
documented retention settings. Old leavers lose their account link and original
email; the account becomes inactive with a non-deliverable pseudonymous address.
Personal domain records and their audit versions are also removed after a
leaver crosses the cutoff, even if the profile was previously pseudonymized.
For active colleagues, performance records expire by business date, historical
versions expire by event time, and current skills/career data remain available.
This retention worker does not replace immediate leaver account deactivation.
Unused push subscriptions expire after 90 days. Production key/storage and
WAL retention remain infrastructure responsibilities.

Analytics caches computed values, not HTML or CSP nonces. Its PostgreSQL cache
table is separate from authentication throttling/TOTP replay storage, so report
eviction cannot weaken authentication. Cache keys bind the authorized engineer
IDs, actor/security version, reporting inputs and a random database revision.
Relevant model saves/deletes advance that revision in the same transaction;
old report entries expire after five minutes. Bulk ORM operations bypass Django
signals and must explicitly call the invalidation helper after domain changes.
The repository also reuses immutable DayFacts within one load rather than
reconstructing the same facts for every trend week.

Parse PostgreSQL URLs with psycopg's libpq parser. Preserve TLS, certificate,
channel-binding and connection-timeout options, including an omitted password
so libpq can use the operator's external password file. Never silently discard
transport-security parameters or substitute SQLite.

Analytics uses actual Sunday-Saturday periods per section 6.6. Native engineer
scorecards and F5 retain their team week. P2 drill-through explicitly carries the
analytics calendar and number of weeks, preserving the exact displayed interval.
A Monday-Sunday native week can legitimately differ from Sunday-Saturday when
Sunday overtime exists; do not discard or reassign final non-working hours to
manufacture parity between different intervals.

The public directory selects only the five permitted fields. Read-only reference
details render values, not disabled foreign-key forms that would disclose other
accounts. Calendar, planner, schedule list and CSV use a database CASE projection
for private absence values, with notes deferred. Peers and Leadership do not
receive raw reasons in a who-is-away query.

Live day totals/utilization and leave-day previews call the same pure rules as
submission. JavaScript only dispatches interactions and updates accessible
partials; it contains no duplicate KPI or calendar equations. Preview endpoints
enforce scope and date windows and never mutate logs. Date-only leave previews
exclude the CSRF token and leave type from their GET parameters. Use HTML-valid
data-hx attributes, which HTMX natively supports.

The first successful submission offers notification settings only once and only
when a public VAPID key is configured; browser permission remains an explicit
user action. Career/depth updates are restricted to another managed engineer.
Evidence reviewers receive status-only controls rather than permission to alter
another engineer's submitted description. Anti-self-review still applies to Ops.

The full-size performance fixture measures real PostgreSQL, actual rendered
requests, persisted F5 jobs and the scheduler, with 200 engineers and 365 days
of data. Cold-report and cached P1 timings are recorded separately. A passing
development-host measurement is not a Linux/container performance claim.
The application health probe runs before timing; process/URL initialization is
not request latency after readiness. Every cold-report sample explicitly clears
the analytics cache. The untimed profiler request is separate from all samples.
Run load tests without coverage instrumentation, after the fully instrumented
functional suite; both are required by `make test` and the release gate.

The measured first implementation failed uncached P1 at approximately 4.85 s
p95. Do not mask that with cached-only measurements. Repository projections now
load compact frozen log/category/entry facts rather than constructing redundant
ORM objects and timestamps. All hour aggregation is one pure entry-totals pass.
Quality and target inputs are indexed by authorized engineer, role and team.
The bounded monthly-calendar cache keys the complete immutable team/holiday
inputs, so changed calendars cannot reuse stale counts. Aggregate trends use the
same metric equations without unused target/status presentation detail; their
values/totals are regression-compared to complete scorecards. P1 renders the
targeted level-KPI matrix rather than duplicating every core-KPI table in 200
collapsed panels. P2 and CSV retain every value and target.

My leave has a bounded, team-aligned month picker with a keyboard date-field
fallback, server-calculated working-day previews, leave-type radios and an own
14-day schedule/shift table. Month navigation swaps only the calendar, preserving
selection and the form. A third day selection starts a new range. Existing leave
is status-labelled and non-selectable; the transactional service still enforces
date/type and overlap checks. Calendar display permits the preceding twelve
months for past sick/casual requests; older dates remain available through typed
fields under the same service rules.

Team schedule navigation preserves the team and its native week boundary.
Day rosters consume already-masked schedule facts, never raw leave reasons.
Old/future log dates render read-only and date navigation stays within the
editing window. Totals and validation stay in normal flow: a sticky, growing
warning panel previously obscured the new case-line selector in real Firefox.

Engineer profile edits and engineer CSV imports disable the linked login in the
same transaction when an account is made inactive or any leaving date is
recorded. This includes future leaving dates: the privacy-preserving default is
immediate revocation, not delayed access until that date. Historical employment
calculations still include the last working day. Restoring the profile does not
reactivate the login; a different administrator must explicitly restore access.
Invitation acceptance and direct account activation reject offboarded profiles.
Existing account links cannot be replaced or removed through a profile edit.
Account/profile mutations acquire the shared PostgreSQL advisory lock before
row locks, serializing the two-active-Ops minimum across different accounts.
CSV failure rolls back preceding profile changes and access revocations.

Schedule imports show the actual proposed columns and first 50 valid rows
before confirmation; the full validated batch is still applied atomically.
An approved-leave override requires a separate explicit checkbox and is
rechecked by the transactional service, retaining the leave-request link.
Planner navigation preselects the schedule template rather than the engineer
template. Filling a week preserves every existing manual/leave/import row.

My Skills GET requests no longer create placeholder database ratings. Missing
ratings remain unassessed until an explicit, version-checked POST; radio levels
have no implicit zero, and Undo uses native form reset. The mobile More page
exposes all workspace destinations and reviewer-only review/matrix links.

Earlier nominal 360/390 px Firefox captures were actually 500 px because of a
browser-chrome minimum. The isolated test profile now removes only that chrome
minimum through userChrome.css and asserts actual window.innerWidth before
capture. No application CSP exception or shared browser-profile change is used.
Genuine 360 px testing exposed an account/header overflow, fixed with mobile
wrapping. Passing selected narrow workflows is not complete WCAG acceptance.

Repeated full-size loads exposed PostgreSQL lpad truncating generated entry
numbers once the sequence exceeded six digits. Migration daylog.0005 treats
six digits as a minimum width, preserves every subsequent digit and keeps the
existing sequence, uniqueness and parent/quarter-hour integrity guards.
The database regression exercises exact numbering beyond that boundary.

O3 counts active credentials as earned with no expiry or renewal on/after
today. Its engineer/track percentages use distinct certified engineers divided
by the entire filtered population, including uncertified people. Overdue
credentials count earned/expired records, not planned exams. Retirement warnings
cover recorded retiring exams; the holders table includes only active holders.
Expiry, urgency, coverage and tier aggregation are pure rules over frozen
repository projections. Filters and every table's scoped CSV are validated.

P1 comparisons use the preceding equal week-span, while trend windows remain
the last eight complete Sunday-Saturday weeks independent of the selected
period. P1 category stacks use the last six of those weeks and configured
category colours. Team goals average period-adjusted team targets, not
individual/role overrides; backlog status is the worst engineer-level status,
never judged against the summed backlog. P3 category shares use final logged
hours as the denominator, preserve missing ratios and separate training.
All formulae/window calculations remain in pure rules; report code only loads,
caches and assembles their results. Analytics payload cache version is now v9.

P4 distinguishes the daily escalation-rate counter from workload analysis:
only final time entries on escalation-flagged categories enter the latter.
Cases are distinct within each workload, duplicate entries still contribute
hours, and entries without case numbers are counted explicitly. Entry workload
falls back to the engineer's primary queue, then "Not specified". Net flow is
new assignments minus resolutions; negative flow is green without inventing
a backlog snapshot. Case-detail projections load only on P4.

P7 counts successful channel messages separately from distinct engineer-days
that received daily/catch-up reminders. The completion percentage uses only
those reminded days whose logs are now final; weekly messages never enlarge
its denominator, and an absent denominator remains blank. Its compliance matrix
follows selected reporting weeks, while its eight-complete-week message/final-log
trend ignores the selected week. Non-final logs appear only as scoped status,
hours and anomaly projections, not private log text. Detail loads and cache
identity distinguish P7 from lightweight overview reports.

P5 defaults to the current and following native week when one team is selected,
or Sunday-based weeks for a mixed-team view. Dates may span the six preceding
weeks through next week. Explicit start/end override the legacy week anchor.
Its availability filter changes matrix cells/rows, not the staffing denominator
or independently upcoming requested/approved leave. The average is the mean of
daily rates over employed populations of teams working that day; archived
profiles are included only with the explicit switch and within employment dates.
Missing schedule rows are labelled Not scheduled and marked as staffing estimates.
Leave types are masked in database projections, including CSVs.

P6 uses the shared coverage, gap and validation rules over scoped frozen skill
definitions/ratings. Missing ratings remain blank, known target gaps use validated
levels, and targets that were not recorded are excluded from the average gap.
Growth interests without targets still appear. The fractional average gap has a
decimal formatter; it is not rounded as an integer level. Historical profiles
require Include people who left. Neither workforce dashboard allows validation
POSTs; the independently protected console workspace remains the editing surface.

## Console records and shared editors

M9 snapshots display their persisted shared-engine KPI detail, not a separately
calculated live approximation. Recomputing is Ops-only, requires recent
reauthentication and locks/checks the submitted version before replacing values.
The shared snapshot service now advances versions on every existing-row update;
comments and engineer acknowledgement are preserved. Nullable backlog and
acknowledgement timestamps are also form-blankable, matching their real empty
states rather than rejecting an otherwise valid comment.

The earlier metadata-only Record History has been replaced by authorized
old/new tracked-row values, with private-field masking and actual write-context
actor precedence. Deleted-entry history remains available. Untracked tables use
matching audited console actions and explicitly state that this is not complete
field-level history. Leadership leave records also mask decision comments.

M6 and Engineer 360 reuse the existing independently authorized cell/matrix
editors via HTMX fragments. Focus moves to the editor heading after a swap.
Saves return to the same calendar team/window/day or Engineer 360 Skills tab.
Engineer 360 tables use separate query-preserving pagination where two datasets
share a tab. Configuration team forms use standard IANA choices, typed weekday
checkboxes, 24-hour reminder input and active Team Manager-only reviewer pickers.

Rules were version **1.1.0** after the added pure analytics/workforce/window
functions. Analytics cache identity includes the engine version, so an upgrade
cannot return a payload from the previous engine. Frozen golden inputs and
expected KPI values were not rewritten.

Narrow-screen browser checks wait for fonts and two animation frames after
reaching the exact viewport width, allowing ResizeObserver-driven SVG charts to
finish resizing before measuring overflow. The threshold is unchanged: the
document must not exceed the actual inner width. Both shared table-wrapper
classes scroll intrinsically wide tables rather than expanding the whole page.

## Rules-only boundary and backup integration

Engine **1.2.0** moves remaining application date/week/expiry arithmetic,
due-day/escalation selection, leave horizons and schedule working/hour
normalization into pure shared functions. Authentication/health date offsets
use the same deterministic clock helper. Only fictional seed generation is
exempt from the new source AST boundary guard, which has four negative controls.
Reviewing a manually persisted future log is intentionally rejected, matching
the same bounded-date rule already used by reviewer saves. Frozen KPI inputs
and expected values remain unchanged; cache identity includes the new version.

The existing operator-managed pgBackRest recommendation is now a supplied
MIT-licensed database-image recipe and Compose integration, not a claim that
logical dumps provide PITR. Two independently keyed off-host repositories cover
35 daily days and twelve monthly full copies. The shared command wrapper forces
encryption/synchronous archiving and rejects WAL-dropping queue limits at the
archive command itself. Physical-backup health gates migrations/web/worker.
An isolated, networkless restore project mounts repositories read-only and
disables re-archiving. Signed Debian package pin, actual image builds, non-root
permissions, storage failures, archive/check concurrency, retention and measured
PITR remain unexecuted Linux/operator gates. No cluster configuration or service
was changed on the external validation host.

Compose orchestration `.env` is separate from the runtime-only `APP_ENV_FILE`;
web/worker must never receive owner/admin/cipher credentials. All three deployed
app/database/proxy digests are scanned and bound into release acceptance evidence.
The Python lock was not changed for this integration.

Logical backup format 2 atomically publishes ciphertext and manifest as one
completed directory, flushes files, and flushes directory metadata on POSIX.
Hidden partial bundles are ignored by restore; legacy flat format remains
supported. CLI connection environment now preserves libpq TLS options and
omitted-password `PGPASSFILE` lookup. Actual encrypt/decrypt/restore and failure
cleanup tests pass; POSIX directory-sync error handling is unit-tested, not
native Windows proof of Linux durability. The refreshed full-schema logical
drill matched 68 table counts in 3.225 seconds; temporary identity and target
were removed. It is explicitly not a continuous-WAL/PITR or production-RTO drill.

## Authorized writes, keyboard acceptance and alert target parity

The expanded permission checks exercise successful reference creation/updates
and personal-record edits rather than only denied or GET requests. They check
persisted values, versions, audit records, independent evidence decisions and
unchanged scope after forged/stale writes. The normal `/console/skills` list
is intentionally the Skill Matrix; reference creation uses configuration/admin.
The recompute reauthentication helper already enforces Ops authorization;
forged manager recompute requests were denied before this refinement.

Real light/dark Firefox checks exposed a skip link that scrolled without
focusing main content, default fieldset/grid minima overflowing the 360 px
log form, and dark-mode L3/L4 text inheriting the dark primary-button foreground.
Main is now programmatically focusable, intrinsic form minima can shrink, and
the prescribed white skill text has its own token. Interactive input outlines
use the existing muted token for >=3:1 boundaries; structural border tokens and
the Appendix C palette remain unchanged. Browser sessions collect current
static assets once, avoiding validation against stale WhiteNoise files.
Native WebDriver key actions traverse segmented date controls without repeatedly
refocusing the first date segment. These checks do not certify manual WCAG AA.

Engine 1.2.1 corrects F10's formerly first-row target selection. Frozen snapshot
facts are loaded only through the repository, and effective team thresholds
use the same pure target resolver as KPI calculations. The history query loads
the larger low/high streak count, excludes snapshots after the last completed
team week, and reports missing current snapshots rather than alerting from
obsolete weeks. Noon fallback is retained exactly as SPEC 11.1 requires.
Existing frozen KPI expected values and dependency lock are unchanged.

## Prescribed Make interfaces and physical evidence separation

Make now exposes dev/sample/removal/vendor/upgrade interfaces. Dev reloads the
ASGI source and mounts worker source without a JavaScript build pipeline.
Upgrade requires CI before deploy, and startup bootstrap performs idempotent
reference/settings updates. Native S3 is the default storage overlay; explicit
POSIX composition requires real independently mounted repositories. Encrypted
S3 uses verified TLS and dedicated database/backup egress; isolated S3 restore
uses separate read-only credentials and a separate network, never production
ports/volumes. Compose 2.24.4+ is needed for its `!reset` override.

The former logical restore success could satisfy the readiness drill indicator.
That false equivalence is removed: logical evidence uses a distinct timestamp,
physical backup/WAL timestamps come only from successful agent operations, and
the physical verifier alone records PITR success. Freshness rejects future
timestamps. Direct metadata SQL is checked against actual PostgreSQL; source
preflight is read-only and requires operator-enabled commit tracking.

Physical verification creates a new retained drill project, checks observed
transaction/replay times, target-bracketing UUID sentinels, paused/non-archiving
recovery, complete public schema/counts, exact database image and RPO/RTO.
Structured image-bound evidence must be fresh and numerically consistent;
logical manifests, missing fields and failed/over-budget controls are rejected.
Verifier subprocess tests do not constitute Linux physical-replay proof. Real
image/package/ownership, S3/POSIX outages, retention and WAL replay still require
operator Linux/OCI resources. No settings or services were changed on the
parent-owned PostgreSQL validation helper. The dependency lock is unchanged.

Two readiness values also lacked a complete write path. The release runner now
records checked-image evidence only after all gates pass; web/worker receive
the same non-secret image references used by Compose, so legacy or different-image
CI flags do not verify the current deployment. SMTP verification now has an
explicit Ops inbox-attestation form: only the operator's own successfully sent
recent test under the current configuration is eligible, and fresh
reauthentication/explicit receipt confirmation is required. Configuration
fingerprints contain no credentials. Queuing and SMTP acceptance alone are not
inbox proof; real delivery still needs the operator's live provider/mailbox.
No actual live-mail or CI-release confirmation was performed on the validation host.
