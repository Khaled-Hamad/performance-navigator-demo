# Operations runbook

The supplied PostgreSQL image runs as `postgres` and removes the inherited
root-only `gosu` helper. Do not override its container user to root. Actual
image advisory scans are required in addition to the source/filesystem scan;
unfixed High/Critical operating-system findings still block release.

## Provision and deploy

Use a Linux OCI host, DNS, a TLS domain, SMTP account, independent encrypted
backup storage and an external key custodian. Open only ports 80/443. Pin Python,
PostgreSQL 16+, Caddy and application images by digest and scan them. The supplied
Compose configuration is not host-validated until an actual Linux run succeeds.

Initialize orchestration `.env` and a separate runtime-only `APP_ENV_FILE`, both
mode 0600. Never put migration-owner/admin passwords in `APP_ENV_FILE`: web and
worker receive that file, whereas the migration connection is injected only into
the one-shot migrate service. Provide a long random signing key, separate production
Fernet MFA keys, runtime and migration database URLs, sender/ops mailbox and
approved outbound push hosts. Do not check secrets into source or container
images. URL-encode database passwords. `PGPASSFILE` outside the project is
supported; an omitted URL password is resolved by libpq.

Build the Python image with `make build` and `PYTHON_IMAGE` set to a digest.
The default public package index is `https://pypi.org/simple/`. Where the network
cannot complete verified TLS to its artifact host, select
`PYTHON_PACKAGE_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple/` for the build.
Only these two exact public HTTPS indexes are accepted; never supply credentials,
HTTP URLs or URL parameters. Both tooling hashes and the frozen application
lock remain enforced, and this build-only input is not a runtime dependency.
Publish the resulting image to the operator's OCI registry; set `TSC_IMAGE` to
that digest. There is no dependency on GitHub Container Registry.
Build the database image with `make build-database`, a digest-pinned PostgreSQL
16 Debian base in `POSTGRES_IMAGE`, and the reviewed signed Debian package pin in
`PGBACKREST_DEBIAN_VERSION`. Scan/publish that image and set `TSC_POSTGRES_IMAGE`
to its digest. pgBackRest is MIT-licensed; no Python lock or broker is added.

The supported minimal alternative uses a digest-pinned official Alpine Python
base with the same `make build` target, and an official PostgreSQL 16 Alpine
base with `make build-database-alpine`. The latter compiles the vendored
MIT-licensed pgBackRest 2.60.0 archive in a separate stage, checks its SHA-256
before extraction, and ships only the binary, licence and runtime libraries.
Building it does not contact GitHub. Its restore page-checksum error default
remains enabled. Neither recipe waives actual image advisory scans.
Both Alpine runtimes upgrade inherited packages from their configured signed
stable repositories before adding runtime libraries. A newly pulled immutable
base can still contain packages with available security fixes. Rebuild without
stale layer reuse and scan the resulting image, not just its base or lock.
Alpine's PostgreSQL UID/GID is 70, whereas the examined Debian image uses 999;
never reuse or change ownership of existing database/backup volumes blindly.
Validate ownership and a reviewed isolated upgrade/restore before migration.
The manually installed PostgreSQL and pgBackRest C binaries must be included in
the release inventory and reviewed against upstream advisories: package-image
scan results alone do not attest to their vulnerability coverage.

`make deploy` applies migrations under the owner connection, collects static
assets, then starts web and worker. `deploy/init-db.sh` creates a separate
non-owner runtime role on first database initialization only.

Bootstrap with the migration-owner connection:
`uv run python manage.py tsc_bootstrap --admin-email <operator>`.
Never print invitation links into shared CI logs. Accept each once, enrol MFA
(two primary factors for Ops), appoint at least two Ops administrators and set
team reviewers. Jobs start disabled. Confirm readiness before enabling them.

## Upgrade / rollback

Back up and verify restore capability first. Run the complete CI pipeline against
the candidate immutable image, then stage migrations, static collection and the
same image in production. Review migration reversibility before deployment.
For code-only rollback pin the prior digest. Do not roll back across incompatible
schema changes or run blanket reverse migrations; restore into an isolated
environment and use a reviewed forward repair.

## Backup / restore

`make backup` uses `pg_dump` with a consistent exported snapshot, streams through
`age` encryption, and records a success timestamp only after both tools succeed.
Ciphertext and manifest are flushed and atomically published together in a
completed bundle directory. Restore ignores hidden in-progress bundles and still
supports previously published flat-format backups.
The private age identity must be held off the application host. Copy the
encrypted file and manifest to independent restricted storage.
Use dump/restore clients from the server's pinned PostgreSQL major version.
A newer client's dump may contain session parameters unknown to an older
restore server; never strip those commands or ignore restore errors to claim
a successful drill.

`make logical-restore-drill` requires explicit staging/development, an empty database
named `tsc_restore_*`, a distinct `RESTORE_DATABASE_URL`, the private identity and
PostgreSQL tools. It refuses to overwrite a populated/source database. It
decrypts into `pg_restore`, checks table counts against the consistent snapshot,
checks the four-hour budget and only then records `last_logical_restore_drill`.
Legacy `last_restore_drill` and logical-backup timestamps do not satisfy physical
backup/PITR readiness. The physical agent records `last_physical_backup` and
`last_wal_check` only after successful backups/archive checks; metadata failures
stop the agent. Initial backups may precede application schema creation, so
metadata publication starts once bootstrap has created its table.

**Logical dumps alone do not meet RPO 15 minutes.** The supplied deployment now
includes pgBackRest in the database image, synchronous fail-closed WAL archiving
(`archive_timeout=300`), a physical-backup service, daily full backups with
35-day retention and a separately keyed twelve-monthly-full repository. WAL is
sent to both repositories. The checker forces a WAL switch and verifies arrival;
service health also checks daily/monthly backup freshness. Never configure a
WAL-dropping archive queue limit. The shared command wrapper enforces encryption
and synchronous archiving and rejects these limits on archive-push itself, not
just during scheduler startup. Failed archiving retains WAL on the database
volume, so alert on both archive failures and disk capacity.

Make defaults to native S3 using `deploy/compose.s3.yaml`. Copy
`deploy/pgbackrest.s3.conf.example` to external `PGBACKREST_CONFIG`, supply two
restricted bucket/prefix configurations, endpoints/regions and shared access
keys, and distinct cipher passes. Empty example values intentionally fail.
TLS certificate verification remains enabled; do not disable it for private
endpoints. Repository credentials and decryption keys never enter runtime
web/worker environments. Only database/backup services join `backup-egress`;
operators must restrict that egress to their approved HTTPS object storage,
enforce IAM/prefix isolation, key custody and retention, and test outages.

Alternatively select `BACKUP_COMPOSE_FILE=deploy/compose.posix.yaml` and provision
**independent off-host storage mounts** for
`BACKUP_DAILY_REPOSITORY` and `BACKUP_MONTHLY_REPOSITORY`. Local Docker volumes
are not independent backup storage. Copy `deploy/pgbackrest.conf.example` to
the external `PGBACKREST_CONFIG`, add distinct high-entropy cipher passes held
under the operator's key-custody policy, and restrict it to the pinned image's
postgres UID with mode 0600. The example deliberately contains no usable key.
The command checks actual Linux mount entries for POSIX paths and refuses to
store backups in an unmounted container directory. Neither repository nor cipher
configuration is mounted into web/worker.
Monitor the physical-backup health, pgBackRest logs/repository inventory,
`pg_stat_archiver`, storage availability and capacity. The daily operational
backup alert now checks the physical-backup timestamp. The logical timestamp is
separate; neither timestamp alone is a continuous WAL-lag monitor.

### Physical monthly drill

`make restore-drill` runs `scripts/pitr_drill.py` against the isolated restore
base plus its storage-specific overlay. Each invocation uses a new
`teamscorecard-pitr-<uuid>` project and new data volumes, never the production
volume or `--delta`. Failed and successful projects are retained for inspection;
the operator removes only the exact verified drill project afterwards.
POSIX restore has no network and mounts repositories read-only. S3 restore needs
Compose 2.24.4+ and a dedicated `restore-egress` network to fetch consistency
WAL and replay archives. It publishes no ports, listens only on its private
Unix socket, disables re-archiving and uses **separate**
`PGBACKREST_RESTORE_CONFIG` with read-only bucket/prefix credentials. Apply the
operator's outbound firewall policy; this network is not connected to production.

Prepare a controlled, production-like staging source, with `track_commit_timestamp`
already enabled (the supplied database composition enables it). The verifier
never creates probes or changes source settings. Use the operator's staging
connection to create `public.tsc_pitr_probe (id uuid PRIMARY KEY)`, then commit
one generated UUID in its own transaction. Capture an explicit UTC target after
that commit, quiesce unrelated fixture writers, and capture **all public table
names/counts at the target**. Commit a second distinct generated UUID strictly
after the target. Ensure the full backup and required WAL have reached storage.
Do not put customer data in probes or expectation files.

Supply these operator-owned variables:

| Variable | Required value |
|---|---|
| `APP_ENV` | `staging` (or isolated development) |
| `PITR_SOURCE_DATABASE_URL` | Readable staging source connection; password through external libpq credentials, not the repository |
| `RESTORE_TARGET` | Explicit UTC timestamp between the actual two probe commits |
| `PITR_EXPECTATIONS` | JSON file with `database`, `before_id`, `after_id`, and `counts` mapping **every** public table name to its target row count |
| `PITR_STORAGE` | `s3` (default) or `posix` |
| `PGBACKREST_RESTORE_CONFIG` | External mode-0600 configuration, decryption passes and read-only repository credentials |
| `TSC_IMAGE`, `TSC_POSTGRES_IMAGE`, `CADDY_IMAGE` | The three immutable release image references |
| `DATABASE_URL`, `DJANGO_SECRET_KEY` | Application connection/configuration used only to record successful readiness after verification |

The source preflight is read-only and uses PostgreSQL's actual transaction commit
timestamps, including the latest observed source-cluster commit. Container-local
psql verifies the exact database image, paused recovery, disabled re-archiving,
pre-target presence/post-target absence, complete public schema and all expected
counts. RPO is observed source commit minus last replayed commit (maximum
900 seconds); RTO includes preflight, restore, startup and verification (maximum
14,400 seconds). This is a controlled drill measurement, not continuous proof
of production RPO under every failure mode.
Only then is `artifacts/pitr-drill.json` flushed/atomically published and
`last_pitr_drill` recorded. The release gate requires matching immutable images,
fresh structured physical evidence, actual timestamp/metric consistency,
sentinels and counts; a logical manifest cannot pass as WAL evidence.
Separately exercise monthly repository recovery, retained points, outages and
production-like workload/failure scenarios. Never point the drill at production
Compose volumes, and do not promote its deliberately paused database.

**These configurations have not been executed on this Windows validation host.**
The immutable image build/package pin, non-root volume/socket permissions,
archive/check concurrency, independent storage outage behavior, retention and
real PITR/RPO/RTO remain Linux/operator release gates, not inferred acceptance
from configuration or the passing encrypted logical drill.
Native PostgreSQL metadata SQL and drill verifier/orchestration controls are
tested here; subprocess mocks are not physical-restore evidence.

Release evidence must bind `images` for `TSC_IMAGE`, `TSC_POSTGRES_IMAGE` and
`CADDY_IMAGE`, in addition to the existing app `image` field. The release runner
scans all three immutable images and rejects acceptance evidence from a different
database or proxy image. Do not fabricate passed WAL, accessibility or pilot
artifacts to satisfy this gate.
Only after the complete runner succeeds does it record image-bound CI evidence
in the application database selected by its `DATABASE_URL`. Compose injects
non-secret image references into web/worker; readiness checks this exact image
set rather than accepting a legacy Boolean. Run the operator procedure against
the intended acceptance database; never copy an unverified green flag.

For SMTP, send a test from **Channels**, wait for successful worker delivery,
check the actual mailbox, and explicitly confirm receipt of your own test.
Confirmation requires fresh Ops reauthentication, a successful email delivery
from the last 24 hours and the unchanged SMTP configuration. Queued, failed,
other users' or stale-configuration tests cannot confirm receipt. The setting
stores a configuration fingerprint and confirmation audit, not credentials;
changing host/account/sender/TLS/backend requires a new test. This records the
Ops operator's inbox attestation, not an automatic guarantee of external receipt.

## Routine incidents

For local acceptance, the full functional run writes `artifacts/pytest.xml`
and current-source permission/job inventory files. Run
`uv run --frozen python -m scripts.check_acceptance_inventory` afterwards;
it rejects stale evidence, failed/missing test references and missing finite
role/job scenarios. `make test` and the release runner enforce this step.
Then run the separate uninstrumented load test. Passing native-host controls
does not replace immutable Linux image, physical WAL/PITR or live-channel
acceptance. The generated inventory explicitly lists these exclusions.

Static ASGI responses use WhiteNoise with bounded asynchronous file reads.
CSV/subject-access exports likewise read scoped querysets incrementally;
do not restore silent row caps, whole-file ASGI buffering, or warning filters
as an incident workaround. Static conditional/range/HEAD behavior and export
formula protection are covered by regression tests.

| Situation | Procedure |
|---|---|
| Worker stale | Check PostgreSQL and worker process; inspect failed runs; restart the same image, not a second untracked scheduler. Slot constraints protect repeat ticks. Review queued/failed deliveries. |
| SMTP failure | Check host/TLS/credentials, sender and ops mailbox, SPF/DKIM/DMARC and provider limits. Inspect outbox attempts. Never mark delivered solely because SMTP accepted it. |
| Push failure | Verify VAPID pair, subject, endpoint allowlist, opt-in and device HTTPS/PWA support. Expired subscriptions require user opt-in again. Email fallback remains. |
| Certificate failure | Check DNS, ports, Caddy persistent volumes and CA rate limits. Do not disable HTTPS redirects or secure cookies. |
| New country/team | Configure IANA zone, work-week mask, office-specific holidays, reminder wall time, reviewers, minimum staffing, shifts and targets; run DST/calendar tests. |
| Offboarding | Reauthenticate and record the engineer's leaving date or deactivate their profile. The profile/CSV transaction immediately disables the linked login, including for a future date, invalidates sessions and protects the two-active-Ops minimum. Review/revoke API tokens and unassign reviewer roles through administration. Preserve historical measures according to approved retention. |
| MFA reset | Independently verify the employee through the approved helpdesk process, reauthenticate as Ops, revoke sessions/tokens, remove compromised factors, issue a new single-use invitation/recovery workflow. Never email a TOTP seed. |
| Suspected breach | Isolate ingress, revoke sessions/tokens, preserve restricted audit evidence, rotate signing/DB/SMTP/VAPID/MFA keys as appropriate; notify security/privacy owners. |

For a mistaken offboarding, a different administrator first restores the
engineer profile (active, no leaving date), then explicitly reactivates the
account. Restoring the profile never silently enables login. An existing linked
account cannot be swapped or unlinked through a profile edit. Failed multi-row
CSV imports roll back earlier account/profile changes; inspect the preview and
correct it rather than assuming some rows succeeded.

## Key rotation and maintenance

For session signing, deploy the new key and prior `DJANGO_SECRET_KEY_FALLBACKS`,
then remove the old key after the approved session window (or immediately revoke
all sessions during an incident). For MFA, add the new Fernet key first, re-encrypt
existing authenticator secrets under an independently reviewed maintenance
procedure, then remove the prior key only after verification. VAPID rotation
requires devices to re-subscribe; do not silently reuse old subscription keys.

Monthly: stage dependency/base-image updates, regenerate hash locks/vendor
checksums, verify canonical hashes and licences, run scans/SBOM/full acceptance,
perform a restore drill and review retention. No automatic dependency update is
authorized to skip these controls.
