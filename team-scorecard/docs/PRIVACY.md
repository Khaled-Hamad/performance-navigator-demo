# Employee privacy notice - operator review required

Purpose: help engineers record work, request availability changes, develop skills
and hold supportive career conversations. Metrics are not a stand-alone basis
for disciplinary, compensation or promotion decisions.

Collected records: account name/email, role/team, schedule, leave, daily aggregate
case counts and case numbers, quarter-hour category entries, quality aggregates,
skill ratings, career evidence/certifications, scorecards, notifications, limited
security metadata and coaching notes. **Never enter customer names, email
addresses, message content or attachments.** Free-text validators reject email
addresses; human operators must still avoid all other customer personal data.

| Viewer | Access |
|---|---|
| Engineer | Own logs, scorecard, leave, skills and career data; own explicitly shared coaching; public team directory and Away-masked schedule |
| Team reviewer | Managed teams; cannot review their own days, leave, skills or evidence |
| Leadership | Read-only cross-team performance; leave reasons are Away; no coaching |
| Ops Admin | Administration and organizational data, including coaching under the selected SPEC default; anti-self-review still applies |

The assistant's tools are bound to the signed-in engineer. Away queries project
names/dates, never reasons. The deterministic parser requires no external model.
Assistant action logs contain action/outcome, not prompt or conversation text.
Do not enable a remote model until its data-flow and privacy agreement are
reviewed; configured but unsupported adapters must remain disabled.

Own-data JSON export excludes private manager notes. All exports are scoped and
audited. CSV output neutralizes formula-leading characters. Backups and audit
retention can delay final erasure; account deactivation is immediate access
revocation, not a claim that all historical data has been erased.

Recording any leaving date, even a future date, or deactivating the engineer
profile immediately disables the linked login and invalidates its sessions in
the same transaction. Restoring the profile alone does not restore access;
independent account administration is required. History retains the inclusive
last working day for reporting until the approved retention cutoff.

Default retention: performance 1,095 days, reminders/security events 400 days,
notifications/assistant actions 90 days, job runs 180 days; encrypted backups
35-day PITR and twelve monthly copies. Daily logs, entries, scorecards and quality
records expire by their business date. Personal-record audit versions expire at
the performance-retention cutoff, including superseded coaching, skill, leave,
career and profile text. After a leaver crosses that cutoff, housekeeping removes
their remaining personal domain records and audit versions before anonymizing
the profile and linked account. Repeated cleanup also covers already-anonymized
profiles; current colleagues' current skills and career credentials are retained.
Housekeeping is off by default and requires operator-approved retention settings.
Backup/PITR retention and privileged maintenance grants still require deployment
evidence; see GO-LIVE.md. A worker is not authorized to bypass append-only audit
controls merely because the owner-role development fixture can exercise cleanup.

The employer/operator must establish legal basis, employee notice, controller
contact, access/rectification/deletion procedure, hosting region and approved
retention before real employees are onboarded. No legal approval is implied.
