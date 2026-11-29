# Team ScoreCard build spec — Repository layout, documents and design tokens (Appendices B–C)

> Part of the Team ScoreCard full-stack build spec v1.0 (30 Oct 2026). Section numbers match `assets/SPEC.md`. Non-negotiables (section 1.2) and security (section 13) override everything.

## Appendix B — Repository layout and documents to produce

```text
teamscorecard/
├── SPEC.md                 this file
├── AGENTS.md               kickoff prompt + "read SPEC.md first"
├── README.md               what it is, quick start (dev), links to docs
├── Makefile  pyproject.toml  uv.lock  Dockerfile  compose.yaml  compose.dev.yaml  Caddyfile  .env.example
├── src/teamscorecard/
│   ├── core/ accounts/ org/ rules/ daylog/ schedule/ skills/ scorecards/ career/
│   ├── notify/ jobs/ analytics/ myday/ console/ assistant/ api/ setup/
│   ├── templates/          base layout, components, pages, email templates (HTML + text)
│   └── static/             css/ (tokens, components) · js/ (no inline scripts) · vendor/ + CHECKSUMS · icons/
├── tests/
│   ├── unit/ integration/ permissions/ jobs/ golden/ e2e/ security/
│   └── conftest.py         factories, frozen clocks, sample-data fixture
├── docs/
│   ├── DECISIONS.md        every choice the spec left open, with date and reason
│   ├── SECURITY.md         threat model, ASVS L2 evidence, how to report a vulnerability
│   ├── PRIVACY.md          data collected, purpose, who sees what, retention, assistant data flow
│   ├── OPERATIONS.md       deploy, upgrade, rollback, backup / restore, secrets rotation, runbooks
│   ├── GO-LIVE.md          the checklist of section 15 for operators
│   ├── ADMIN-GUIDE.md      teams, people, roles, targets, ladder, channels, jobs, imports
│   ├── MANAGER-GUIDE.md    review, leave, schedule, skills, scorecards, coaching, promotion
│   ├── ENGINEER-GUIDE.md   log my day, scorecard, leave, skills, growth, notifications, assistant
│   ├── THIRD-PARTY.md      every dependency with version and licence
│   └── CHANGELOG.md
└── ci/                     example pipelines (GitLab CI, Forgejo Actions, Woodpecker) that all call `make ci`
```

---

## Appendix C — Design tokens and UI conventions

**Colours** (kept from the v1.1 palette so the look stays familiar):

| Token | Hex | Use |
|---|---|---|
| brand / brand-dark / brand-soft | #0F6CBD / #0C3B5E / #E8F1FB | Primary actions, header, selection |
| bg / card / border | #F5F6F8 / #FFFFFF / #D6DBE1 | Surfaces |
| text / muted / neutral-bg | #1B1F24 / #55606E / #EEF1F4 | Text |
| good / good-bg | #0B6A35 / #DFF3E6 | **On track** |
| warn / warn-bg | #7A4A00 / #FFF0D1 | **Watch**, pending leave |
| bad / bad-bg | #A4262C / #FDE7E9 | **Needs support**, approved leave on the calendar, blocking errors |
| remote / remote-bg | #0B4F8A / #E1EDFB | Remote days |
| training / training-bg | #5B2A86 / #EFE6FB | Training days, public holidays on the leave calendar |
| skill L0 · L1 · L2 · L3 · L4 | #F1F3F5 · #DCEBFA · #A9CDF2 · #2A72B8 · #0B4A86 | Heat map (white text on L3 and L4) |
| chart series | #0F6CBD #0C3B5E #2A72B8 #0B6A35 #7A4A00 #5B2A86 #0B5C5C #8A3A0F #A4262C #55606E #A9CDF2 #0B4F8A | Charts; categories use their own colour |

**Conventions.** System font stack; tabular numbers in tables and tiles; 16 px base on phones, 14 px in console tables. Status is always text plus colour (never colour alone). Dark mode through `prefers-color-scheme` with tokens that keep 4.5:1 contrast. Components: app shell and navigation, chips, status badge, KPI tile with bullet bar, − / + stepper, hours row and case line, month calendar, schedule grid, heat-map cell, sortable table with sticky header, filter bar, side panel, confirmation dialog, toast (`aria-live`), empty and error states, loading skeletons. Language is plain and supportive: *Needs support*, never *poor performance*.
