# Administrator guide

Accept an invitation, enrol two independent passkeys/TOTP authenticators and
retain recovery codes offline. Reauthenticate before sensitive administration.
There is no public signup or implicit superuser role bypass.

Configuration lists expose the SPEC reference tables. Create teams with IANA
zones, explicit custom working days, team-manager-role reviewers, office,
reminder wall time/channel and minimum staffing. Add engineers with the exact
invitation email; their account links on acceptance. Enter leaving dates rather
than deleting historical people. Targets require exactly one matching scope;
engineer overrides role, which overrides team.

Use Users & roles to invite; API tokens are displayed once, stored hashed,
short-lived and restricted by existing user scope. Jobs start disabled. Configure
SMTP, sender, ops mailbox and VAPID before enabling notifications. A successful
test submission is not proof of delivery. Use job run history and channel logs
to investigate failures.

Supported headless operations:

```text
manage.py tsc_bootstrap --update
manage.py tsc_reference export reference.json
manage.py tsc_reference import reference.json
manage.py tsc_recompute_scorecards --from 2026-10-01 --to 2026-10-29
manage.py run_job F8 --team "<exact team name>" --week-start 2026-11-01
manage.py tsc_remove_sample_data
manage.py tsc_check
```

Reference export excludes users, people, secrets and personal KPI targets.
Reference import is transactional and resolves relationships by name. Export
from staging only after reviewing its organization-specific reference values.
Sample deletion targets only explicitly marked example.com engineers and
deactivates their linked accounts; it preserves audit/reference rows.

The readiness page shows automatic evidence checks and default confirmations.
Do not manually edit operational heartbeat/backup/CI timestamps to make it green.
Some SPEC administration conveniences remain acceptance gaps in GO-LIVE.md.
