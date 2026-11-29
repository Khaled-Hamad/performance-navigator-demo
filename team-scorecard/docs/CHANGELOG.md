# Changelog

## 0.1.0 - release pending

- 27 November: apply the Navigator design to the authenticated workspace;
  no new schema or application dependency. Keep directory navigation
  field-minimal and public assets session-neutral across MFA cookie rotation.
- Pin the existing development-only Semgrep dependency `wcmatch` to 11.2
  for CVE-2026-132276. Verify the frozen lock against canonical package metadata;
  keep all scanner checks and dependency advisory thresholds intact.
- The pre-latency source passed **570 non-load tests**, **95.3186%** combined coverage,
  the source-bound permission/job inventory, real Firefox and Nu, and the
  rebuilt, independently scanned Linux application image. Two full-size runs
  miss the My Day and uncached P1 budgets. See GO-LIVE.md for measurements
  and remaining release gates. No production release was made.
- Compile My Day templates at service startup and remove redundant analytics
  period, date-window and projection work. My Day passed all three revised
  full-size measurements; uncached Team Overview remained above 1.5 s at p95.
- Verify the prior latency source with **571 non-load tests**, **95.3584%** combined
  coverage, the finite inventory and a separately rebuilt and scanned Linux
  app image.
- Reuse authorized report rows for unfiltered engineer options, drop unused
  account joins and score only the facts in each period. All native full-size
  budgets pass on the updated source; uncached Team Overview p95 is **1.148 s**.
  No earlier failed measurement was discarded. Production release remains blocked.
- Refresh the backup image against signed Alpine packages to fix the newly
  reported libxml2 advisory. Preserve the failed old-image scan and verify
  the actual rebuilt archive.

- 19 November: signed stable Alpine runtime upgrades remediate newly identified
  Kerberos/libxslt image advisories. Actual final application and backup archives
  scan clean; Caddy 2.11.9 still has two High findings and blocks release.
- Correct ZAP's invalid auto-update configuration keys to real `start.*` keys;
  verify persisted settings in the actual scanner without disabling passive
  rules or changing thresholds/timeouts.
- Fix a proven public-PWA-request session race that could erase concurrent
  TOTP enrollment state. Public assets no longer mutate sessions or extend idle
  activity; account/protected expiry and revocation checks remain enforced.
- Historical 19 November full run: **562 passed**, zero failures/skips/warnings,
  **95.3340132585%** combined coverage; all required bars and finite inventory
  pass. Nu accepts 78 pages plus one email; passive ZAP covers 184 URLs with
  1,236 risk-0 alerts and no Low/Medium/High, not an exhaustive audit.
- Separate full-size load confirmation passes unchanged budgets. Retain the
  preceding failed P1 timing measurement explicitly; no code, sample or budget
  changes between those measurements. Production latency remains unaccepted.
- Rebuild the 19 November application image after the session fix;
  hardened Linux runtime and five Compose syntax checks pass. Verify the
  unchanged backup's five build inputs against its actual earlier Make archive.

- Initial Django/PostgreSQL application and migrations, pure rules/facts boundary,
  invite/MFA/session policy, transactional log/leave/skills/career services.
- Engineer portal, scoped console/reference forms, initial live analytics and
  optional deterministic draft-only assistant.
- PostgreSQL-backed job scheduling and persistent delivery outbox; local vendored
  browser libraries with checksums.
- Frozen 29 October 2026 golden data, permission/integration/job/property tests
  and real Firefox/TOTP workflow acceptance.
- Portable deployment and fail-closed verification/backup tooling and runbooks.
- Engine 1.2.1 shared effective-date alert targets, full configured streak depth
  and explicit missing-week outcomes; clock-fold and weekly dependency checks.
- Authorized reference/personal alias write regressions; actual two-theme
  keyboard/contrast checks and fixes for skip focus and narrow log-form sizing.
- Prescribed Make dev/sample/removal/vendor/upgrade interfaces, idempotent
  startup updates, native TLS-verified S3 and explicitly mounted POSIX storage.
- New-volume physical PITR verifier with observed transaction/replay timestamps,
  complete schema/counts, sentinel checks, image binding and fail-closed RPO/RTO.
  Logical backups/restores no longer satisfy physical readiness or alert checks.
- Explicit own-inbox SMTP test confirmation, configuration-bound receipt
  evidence and current-image CI readiness; no live-provider verification is implied.
- Current-team/leaver switches and historical Engineer 360 scope regressions.
- Recursive URL/allauth/API, resource-alias, role/scope and action/state/tab
  acceptance inventories, validated against successful current-source full-run
  pytest references; complete unsafe-handler CSRF controls.
- Finite Cairo/Dublin/Custom F1-F10 scenarios, actual PostgreSQL queue dispatch,
  duplicate execution, scheduled SMTP retry and concurrent decision controls.
- Explicit HTTPS URL form defaults and bounded asynchronous WhiteNoise static
  reads; complete incremental CSV/subject-access exports without row caps or
  whole-file ASGI buffering.
- Historical 519-test full run without skips/warnings, source-bound finite acceptance
  inventory and separate 200-engineer/year load pass. See GO-LIVE.md for exact
  counts, coverage, budgets and bounded scanner/browser evidence.
- Source fingerprints now cover deployment/binary assets, reject symbolic
  inputs and use fixed-size content hashes to prevent binary framing collisions.
- Actual Linux builds exposed unfixed Debian image advisories. Preserve that
  recipe and add the proven supported Alpine alternative, offline
  checksum-bound pgBackRest 2.60.0 and nonroot runtime ownership.
- All three recipes now participate in actual Trivy configuration detection
  and pass 60 checks. Final derived Alpine app/backup archives have no identified
  High/Critical findings; the public Caddy candidate still blocks release.
- Correct the first-of-month Firefox quality fixture by selecting the saved
  month explicitly; frozen closed-week/current-month parity is preserved.
  The 532-pass/one-failure run and intermediate interrupted run are superseded;
  the historical 2 November source-bound run passed: 551 tests, zero failures/skips/
  warnings, 95.2672534762% combined coverage, every rules/repository branch
  covered and prescribed service bars passed.
- Refreshed 89-leaf/six-role/three-scope inventory validates 20,491 permission
  and 168 calendar/job controls against 175 references in the successful run.
  Nu accepts 78 pages plus one email; passive ZAP covers 210 URLs with 2,091
  risk-0 alerts and no Low/Medium/High findings, not an exhaustive audit.
- Separate uninstrumented 200-engineer/year load passes all unchanged
  performance budgets. Actual immutable Alpine image inputs remain byte-equal
  after scanner/test refinements; raw source hashes and provenance are explicit.
- Raw Trivy metadata retains the verified public CPython signing fingerprint.
  Rule-local exact classification preserves credential/source detections in
  actual native negative controls; no secret, advisory or assertion waiver.

This is not a production-ready release. GO-LIVE.md tracks unverified
Linux/infrastructure/live-provider and independent acceptance gates.
