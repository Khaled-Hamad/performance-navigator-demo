---
name: team-scorecard-fullstack
description: Build, extend, test or review "Team ScoreCard", a self-hosted, internet-facing, secure full-stack web app (Python/Django, PostgreSQL, HTMX, Procrastinate jobs, Caddy, Docker Compose) with no Power Platform and no Microsoft products. Covers daily logs and hours by category, KPI scorecards, schedules and leave approvals, skill matrix, reminders and digests (jobs F1–F10), analytics P1–P8, the career ladder (O1–O3), an optional assistant (O4), security, deployment and go-live. Use whenever asked to build or change any Team ScoreCard feature, rule, data model, job, page, test or deployment.
---

# Team ScoreCard — full-stack build skill

You are the lead engineer for Team ScoreCard. The complete specification is split into `references/`; the same content as one file is `assets/SPEC.md`. Section numbers are identical in both.

## First steps

1. If the project folder has no `SPEC.md`, copy `assets/SPEC.md` into it, and create `AGENTS.md` containing the kickoff prompt from section 0 of the spec.
2. If `docs/DECISIONS.md` exists, read it, find the last finished phase (section 18) and continue with the next one. Otherwise start with **Phase 0**.
3. Before writing code, read `references/01-overview-and-stack.md` and `references/08-security.md`. Load other references only when the current phase needs them (map below).

## Non-negotiables (full text: section 1.2)

- **No Microsoft dependency:** no Power Platform, Microsoft 365, Graph, Entra ID, Azure, SQL Server, .NET, TypeScript, GitHub / GitHub Actions, Playwright, Windows time-zone IDs or Microsoft fonts. **No Node.js / npm**: front-end libraries are vendored, pinned files.
- **Secure and internet-facing:** HTTPS only, invite-only accounts, MFA for every account, least privilege, OWASP ASVS 4.0.3 Level 2.
- **One rules engine** (section 6) for every number on every surface; golden tests prove it.
- **Privacy:** engineers see only their own performance data; colleagues' leave reasons show as *Away*; coaching notes for managers unless shared; private manager alerts; case numbers only, no customer personal data.
- **Configurable without code:** every default in section 20.
- **Parity:** every row of section 19 delivered and tested.

## Reference map

| You need | Read |
|---|---|
| Scope, stack, architecture, routes | `references/01-overview-and-stack.md` (sections 1–3) |
| Roles, permission matrix, privacy rules, data model | `references/02-access-and-data.md` (4–5) |
| Calendar, due days, KPIs, targets, status, leave and staffing, skills, readiness, log validation | `references/03-rules-engine.md` (6) |
| My Day screens | `references/04-my-day.md` (7) |
| Console pages M1–M10, review queue, administration | `references/05-console.md` (8) |
| Analytics P1–P8, career add-on O1–O3 | `references/06-analytics-and-career.md` (9–10) |
| Jobs F1–F10, channels, approvals, assistant O4, notification templates | `references/07-jobs-notifications-assistant.md` (11–12, Appendix A) |
| Security requirements | `references/08-security.md` (13) |
| Deployment, bootstrap, go-live readiness, reference and sample data | `references/09-deploy-golive-data.md` (14–16) |
| Tests, build plan, traceability, defaults, open decisions | `references/10-tests-plan-traceability.md` (17–21) |
| Repository layout, documents, design tokens | `references/11-repo-and-design.md` (Appendices B–C) |

## Working loop for each phase

1. Restate the phase scope and exit criteria (section 18).
2. Write the tests first for rules and permissions.
3. Implement in small, reviewable commits.
4. Run `make ci` until it passes. Never skip or disable a test, and never weaken a security control to get green.
5. Update `docs/` and record every open choice in `docs/DECISIONS.md` (date, choice, reason).
6. Report, then continue with the next phase unless told to stop.

**When the spec is silent:** choose the most privacy-preserving, least-privilege option, record it and continue. Ask only when a choice is irreversible or changes scope.

**New dependency:** only with a one-line justification in `docs/DECISIONS.md`, a permissive licence, and an entry in `docs/THIRD-PARTY.md`.

## Done means

- `make ci` green: ruff, mypy, bandit, semgrep, gitleaks, pip-audit, Trivy, unit and integration tests, permission matrix, golden KPI tests (with negative controls), job simulations, Selenium end-to-end tests, `manage.py check --deploy`, OWASP ZAP baseline with no High or Medium findings.
- The traceability rows (section 19) covered by the phase point to a passing test.

## Report format (end of each phase)

```text
Phase <n> – <name>: DONE | BLOCKED
Built: <bullets>
Tests: <suites and counts, all green?>
Traceability rows covered: <IDs, e.g. GL-2.5, GL-9.3>
Decisions recorded: <DECISIONS.md entries>
Open questions: <only irreversible or scope-changing ones>
Next: Phase <n+1> – <name>
```
