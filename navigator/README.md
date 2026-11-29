# Performance Navigator

A focused workspace for people, performance, goals and team scheduling, with a slide-inspired palette of midnight navy, muted gold and cool gray.
It is plain HTML, CSS and JavaScript with no build step and no dependencies.

## Run it

Open `index.html` in a browser, or serve the folder (recommended, so every browser behaves the same):

```bash
npx serve .
```

or

```bash
python3 -m http.server 8000
```

Choose **Manager** or an **Employee** demo on the sign-in screen, or enter a demo account manually. Do not enter real credentials. The sign-in screen does not show roster or performance metrics, and its entrance animation respects reduced-motion settings.

## What's in it

| Screen (URL hash) | What it does |
|---|---|
| Sign-in | Demo sign-in. The manager ("You") sees everything; employees see their own data |
| `#home` | Manager: today's planned staffing, team updates and configurable widgets. Employee: personal schedule, goals, and example score trend. Both have role-specific quick actions |
| `#workforce` | Weekly roster with weekday names, color-coded day statuses, onsite/remote plans, and technology coverage. Employees see their own team, with coworkers' time off labeled **Away** |
| `#scorecard` | One screen for individual scorecards and grouped results. Employees see only their own scorecard |
| `#performance` | Per-employee dated check-ins, recorded ratings, and shared follow-ups. Managers also have separate Comments and Analysis fields |
| `#calendar` | Schedule & Leave: work-location counts, daily roster and filters, holidays, 1:1s, leave balances and booking |
| `#skills` | Group matrices and an individual radar view. Managers can edit tracked levels; employees see their own ratings |
| `#goals` | Company-wide and explicitly scoped KPIs and OKRs, plus team goals. Managers only |
| `#learning` | Per-employee learning plan with status, target dates, next steps, and optional Skills Matrix links |
| `#hiring` | Manager-only open roles board, with stage filters, target dates, and next steps |
| `#templates` | Manager-only Dashboards library with 130 SlideTeam builders and 498 selectable variant references |
| `#dashboards` | Saved workspace dashboards created from a library reference |
| `#manage` | Managers only. Editors can manage employees, teams, KPIs, OKRs, leave policy, holidays, availability and skill lists |
| `#preferences` | Account, calendar preferences, theme |
| `#appearance` | Accent color, glass opacity and blur, corner radius, home widgets |

The sidebar groups screens under Workspace, Scheduling, Performance, Development, Team operations, Dashboards and Preferences. Skills and Learning sit together; Hiring and Manage are available under Team operations for managers. Use **Compact sidebar** to switch between labels and icons on desktop; that preference stays in your browser. Phones keep the bottom bar and grouped More menu.

### Hiring, learning, and check-ins

- **Hiring** uses the same open roles as Manage. Add a vacancy or update its hiring stage, target date, and next step. It does not store applicant profiles.
- **Learning** lets the workspace manager assign activities to people in their reporting tree. Employees can read their own plan. Completing an activity does not change its linked skill's level.
- **Performance & 1:1s** lets the workspace manager record planned, completed, or cancelled check-ins. The employee reads their own dates, ratings, shared summaries, and next steps. Only completed check-ins accept a rating. These records are separate from generated Scorecard examples and do not send invites or change the recurring schedule.
- **Manager notes** are stored separately from shared check-ins and are not shown in employee views. The demo does not provide server-side privacy: only enter fictional notes and records, never confidential performance or candidate data.
- Home and Schedule & Leave show configured recurring 1:1s, not guessed meetings. Configure recurrence under **Manage → Employees**; CSV import does not set a schedule.

### Dashboards

Open **Dashboards → Template library** and search by topic or filter by category. Pick a variant and either **Open original** on SlideTeam or **Create screen** with editable Performance Navigator widgets. New screens appear in **Saved dashboards**; their widgets use existing Workforce, Scorecard, Skills, and KPI/OKR records. They do not recreate the external template or its industry-specific charts.

The [SlideTeam index](https://www.slideteam.net/tools/Dashboard) is the source of the builders and variant identifiers. The app stores only reference metadata; it does not bundle templates, artwork or sample figures, or send workspace data to SlideTeam. The external builder is subject to [SlideTeam's license](https://www.slideteam.net/help-center/understanding-slideteam-licenses). Browsing and saved screens work without contacting SlideTeam until an original link is opened.

### Workforce planning

- Working cells show **Working (O)** for onsite, **Working (R)** for remote, and **Working (NA)** in red when no location is set. Public holidays, leave, and non-working days do not count as working. The roster groups designated weekly rest under **Weekend** and other unscheduled weekdays under **OoO**; the Egypt policy still distinguishes paid weekly rest internally. Managers and the employee can see the employee's own leave types; coworkers see **Away**.
- **View by** is in the Team schedule toolbar. Selecting an individual, customer, technology, manager, location or team changes the roster, monthly work plans, and staffing summary to that scope. Employees' options are limited to their permitted roster.
- Wide screens show the full week. At phone widths, the roster shows the selected day; use **Change day** to move within the week or **Jump to date** to select another date. **Status & location** opens the same filters, and permitted per-person monthly plans appear below the roster.
- The team schedule's color-coded chips filter roster rows for the selected date. Multiple chips in a group match any selected option; selected groups are combined. **Available** means scheduled to work, **Away** means on leave, and **OoO** includes leave, public holidays, and days off. **Not set** means a working day without a location. Filters do not change staffing or monthly totals.
- Set recurring work locations and the company **monthly onsite minimum (RTO)** in **Manage → Schedule & availability**. Managers with edit access can also click a working roster cell to set an exception for that date or restore the weekly plan. No location or minimum is assumed for existing records.
- The monthly counters follow the selected date's calendar month and count **planned**, not observed, onsite and remote days. Leave, public holidays and days off don't count toward the minimum, and an unset location never counts as onsite. Monthly per-person totals are private to the employee and managers. Whole-team staffing checks still count all working locations.
- A **Technology** view in Workforce or Skills includes explicit assignments and tracked Skills Matrix entries. Managers see each person's matrix level and the number working at **Proficient (3) or higher**. An assignment alone does not qualify, and employees cannot see coworkers' levels.
- **Open Schedule & Leave** carries the Workforce date and roster filters. Managers keep their selected Workforce scope. Employees' Schedule & Leave remains personal.

### Schedule & Leave

- The calendar uses the full width. Week and month views show location totals and labeled color indicators for holidays, leave, and other events. Select a date to open its roster. Color is supplementary to the status codes and key.
- Leave balances below the calendar show allowance, taken, booked, and remaining days by type for the selected year. Types without a fixed planning allowance are marked as HR references. Managers can choose a person in scope without changing the displayed calendar.
- **Book time off** opens a dialog with dates, leave type, and an estimate of working days in the range. Existing leave rules, overlap checks, and staffing warnings still apply. The local demo accepts one optional fictional PDF, PNG or JPEG up to 2 MB. The attachment is stored separately in this browser (not uploaded or shared); its download appears under **Recorded time off** for the employee or a manager. Never attach medical, identity, or other personal documents. This is not a secure attachment system for HR records.

### Saudi public holidays

Schedule & Leave displays a Saudi reference overlay by default. Choose **Assigned only** to hide the reference. To apply Saudi holidays to an employee's roster and leave calculations, assign **Saudi Arabia — public holidays only** in **Manage → Schedule & availability → Employment policy and hours**. This does not apply Egyptian rules, replace the company calendar for other employees, or set Saudi working days or leave entitlements.

The bundled private-sector calendar includes Founding Day (22 February), National Day (23 September), and the announced 2026 Eid breaks: **19–22 March** and **26–29 May**. No future Eid dates or substitute days are guessed. Add announced dates and verified substitutions in **Additional Saudi holiday dates**. The app excludes assigned holidays from planned work and charged leave; HR handles overlapping-leave extensions, substitute rest and payroll.

Sources: [HRSD holiday rules](https://www.hrsd.gov.sa/en/knowledge-centre/articles/322), [HRSD Founding Day announcement](https://www.hrsd.gov.sa/en/media-center/news/%D8%A5%D8%AC%D8%A7%D8%B2%D8%A9-%E2%81%A7%E2%80%AB%D9%8A%D9%88%D9%85-%D8%A7%D9%84%D8%AA%D8%A3%D8%B3%D9%8A%D8%B3), [2026 Fitr break announcement](https://saudigazette.com.sa/article/659444/saudi-arabia/4-day-eid-al-fitr-holiday-for-private-and-non-profit-sectors), and [Saudi Press Agency Arafat date](https://www.spa.gov.sa/N2587986).

### Egypt private-sector planning

**Manage → Schedule & availability → Employee availability** lets a manager select **Egypt — ordinary private-sector work**, enter a regular same-day shift and break in Cairo local time, and designate a non-working day as paid weekly rest. Existing employees are not assigned Egyptian rules based on a name or location. The rules apply to the profile on dates from **1 September 2025**. Other profiles keep their company calendar.

- **Working hours and availability (Arts. 96–100, 117–120):** the recurring shift checks 8 actual hours/day, 48/week, 60 minutes of break, no more than five continuous hours, a ten-hour ordinary shift span, and weekly rest after at most six consecutive scheduled days. Remote and onsite work use the same rules. Overnight, split, reduced-hour and exempt arrangements require HR review. Return-to-office targets remain company policy.
- **Leave (Arts. 54–57, 124–131):** recorded holidays and non-working days do not charge annual leave. Casual leave is included in annual leave and limited to seven scheduled days per calendar year and two per occurrence. Where a full service year is known, the planner shows the 21- or 30-day service-based reference without reducing the configured benefit. It shows the first-year 15-day reference and flags proration and minimum-leave review. HR confirms enhanced entitlements (including age, prior service and the Article 124 supplementary categories), carryover, the annual-rest provisions and medical or other special leave. Use verified allowances; do not enter protected traits, diagnoses or documents in this demo. Separate birth-day, maternity, childcare, exam, pilgrimage and compensatory-rest records do not reduce annual leave.
- **Holidays (Art. 129; Decree 294/2025):** enter officially observed Egyptian private-sector dates under **Egypt observed public holidays**. They are separate from the company/demo calendar. Substitute dates or a worker's individual religious-holiday rights need HR confirmation; no holiday dates are guessed.
- **Overtime (Arts. 121, 129; Decree 291/2025):** open the planning reference on Workforce Management for a non-persistent ordinary-day estimate. It uses the verified split entered by the operator (at least +35% daytime, +70% nighttime) and flags entered on-premises presence above 12 hours. Weekly-rest and public-holiday compensation are shown separately, not stacked as an hourly multiplier. It does not approve overtime, notify authorities, track attendance, pay wages, verify sector limits, or replace the required records.

Sources: [Official Gazette, Law No. 14 of 2025 (Arabic)](https://www.eta.gov.eg/sites/default/files/2026-03/law.no_.14.of_.2025.pdf), [ILO effective-date record](https://natlex.ilo.org/dyn/natlex2/r/natlex/fe/details?p3_isn=118430), [Decree 291/2025](https://lawhub.info/eg/?p=17302), and [Decree 294/2025](https://lawhub.info/eg/?p=17019). Have Egyptian HR or counsel verify applicability, current sector decisions and the actual employment agreement before use in HR or payroll.

### Reporting views

In Scorecard, Workforce, Skills, and KPIs & OKRs, managers can use **View by** to select an individual, customer, technology, manager, location, team, or all people. Manager means **direct reports**, not everyone below a manager in the org chart. Old `#team-scorecard` links take managers to the Team view of the merged Scorecard.

- Add customer aliases and technology tags under **Manage → Employees**. Use comma-separated tags and no customer personal data. The demo uses fictional `example.com` accounts.
- Scorecard and Workforce group existing person records by those assignments. They do not invent customer-specific scores or shift hours. Team staffing minimums are checked only in whole-team views. Skills uses a matching tracked skill where available; cells for skills outside a person's tracked list are not counted as zero.
- Set **Reporting scope** when editing a KPI or OKR. A scoped view shows that scope's records and records scoped to its individuals. Company-wide records stay in **All people**; they are not relabeled as customer or technology metrics. Edited local databases are not reset or automatically assigned demo tags.

## Design and maintenance

The website design is the reference for the shared navy sidebar, gold actions, page headings, status colors, and desktop and mobile layouts. The site uses live HTML controls and the demo's current data, not embedded mockups or hard-coded design figures.
The interface takes inspiration from the clear hierarchy of [QuickSuite by Filllo](https://dribbble.com/shots/27541064-SaaS-Team-Management-Dashboard-UI-UX-Design-QuickSuite) and the compact collaboration cards of [Conceptzilla](https://dribbble.com/shots/19198544-Task-Collaboration-Team-Management-Dashboard-Design). Its layouts and components are original; no reference artwork or paid UI kits are bundled.

- `css/styles.css` maps the slide template colors to the light and dark modes initialized by `index.html`.
- Desktop uses a fixed workspace sidebar and multi-column dashboard. Below 900px it switches to a branded header and bottom navigation; at narrower widths, Workforce switches to a daily roster and Manage uses a section selector without removing settings.
- Scorecard shows current and previous example scores, quarterly change, and dimension values before the roster. Its expandable data table provides the actual values for the chart.
- Segoe UI is used when installed, with semibold headings and local Aptos and Calibri fallbacks. No font download is required.
- Home includes a text table for the trend and a reporting-lines list alongside the org chart. Dialogs isolate keyboard focus and return it to the opener when closed.
- Navy and gold is the default. Saved accent choices are retained; select **Slide template (navy and gold)** in Customize to restore the palette's accent.
- The app still has no runtime libraries, plugins, connectors, build process or generated assets to maintain.

## Project layout

```
index.html          Page shell: containers for the nav, views, login, modals
css/styles.css      All styles. Color tokens are at the top (light + dark)
js/app.js           The whole app: data model, views, events (one IIFE)
js/egypt-labor.js   Pure Egyptian labour planning reference
js/saudi-holidays.js  Published Saudi private-sector holiday dates
js/talent.js        Hiring, learning and check-in validation and access rules
js/leave-attachments.js  Optional local demo attachment validation and storage
js/local-db.js      Local database: localStorage with the same API as claude.ai's db
data/seed.json      Starting data (readable copy)
data/seed.js        The same data as a script, loaded by index.html
data/dashboard-catalog.js  Public builder names, categories and variant IDs
```

## Data model

`app.js` reads and writes data only through `await claude.use("db")`, a Firestore-style API (`doc`, `collection`, `get`, `set`, `update`, `delete`, `onSnapshot`).

| Collection | Document id | Fields |
|---|---|---|
| `people` | person id | `name`, `title`, `team`, `manager` (person id or null for the top), `location`, optional `customers` and `technologies` (arrays of tags), `start` (YYYY-MM-DD), `open` (true for an open role), optional `hiringPlan` on vacancies (`stage`, `target`, `next`), `oo` ([weekday, "HH:MM"] weekly 1:1), `workDays` ([0-6], 0 = Sunday), optional `workModes` (weekly array indexed 0-6) and `workModeOverrides` (date to mode; null uses the weekly plan), `allow` ({vacation} override), `skills` ({skill: [level 0-4, target 0-4]}), `order` |
| `teams` | team id | `name`, `lead` (person id), `minAvailable` (people who must be in each working day), `skills` (technology list), `goals` ([{title, owner, progress 0-1, status: on/risk/behind/done}]) |
| `kpis` | kpi id | `name`, `format` (number/percent/money), `decimals`, `suffix`, `target`, `lower` (lower is better), `vals` (recent monthly values), optional `scope`, `order` |
| `okrs` | okr id | `objective`, `owner`, `krs` ([{label, note, progress 0-1}]), optional `scope`, `order` |
| `leave` | person id | `pid`, `entries` ([{id, from, to, type}]); local demo entries with a file have a `localAttachment` flag, but no file contents or original filename |
| `growth` | person id | `learning` (activity records with status, skill, target, next step), `checkins` (dated records with status, optional time and rating, shared summary and next steps) |
| `growthNotes/{managerId}/employees` | person id | Manager-only view fields `comments` and `analysis`, not stored in the shared `growth` document |
| `dashboards` | dashboard id | `title`, manager `owner` ID, source `builder` and `variant` IDs, and `widgets` (workspace widget IDs) |
| `config/policy` | (one document) | `allow` ({vacation, sick, personal}), `holidays` ({"YYYY-MM-DD": name}), `coreSkills`, `quarter`, optional `rtoMinimumDays` (0-31, 0 disables) |

Metric `scope` is `{kind, value}`: employee or manager ID, team name, or normalized customer, technology or location label. Omitted or `null` means company-wide. `rebuild()` in `app.js` turns these documents into the in-memory structures the views use.

Country calendars use optional `laborPolicy` (`company`, `egypt`, `saudi`), with `egyptShift` and `weeklyRestDay` for Egypt. `config/policy` stores optional `egyptHolidays` and `saudiHolidays` maps (observed date → label). Existing leave IDs and `vacation`/`sick`/`personal` types do not change. The browser has no new dependencies; contributors with Node installed can run `node --test tests`.

## Things to know before you build on it

- **Sign-in is a demo.** Manager-only routes are hidden and blocked in employee views, but all seed and local database data is accessible in the browser. Use fictional data only. Real accounts and data require server-side authentication and authorization.
- **Scorecard scores are generated examples** (`scores()` in `app.js`, seeded per person). Manager-entered check-in ratings are stored and displayed separately in Performance & 1:1s.
- **Local data stays in one browser.** `js/local-db.js` saves to localStorage. To share data between people, swap it for a real backend (next section).
- **Profile photos and look-and-feel settings** are kept in localStorage per browser on purpose.

## Moving to a real backend

Replace `js/local-db.js` with an adapter that sets `window.claude = { use }` and returns an object with the same methods. Firestore maps almost one to one:

- `db.doc(path)` → `doc(firestore, path)`
- `db.collection(path)` → `collection(firestore, path)`
- `set` → `setDoc`, `update` → `updateDoc`, `delete` → `deleteDoc`, `onSnapshot` → `onSnapshot`

Snapshots must expose `id`, `exists` and `data()`. Errors should carry a `code` (`invalid_argument` means "not allowed"; see `writeErr()`).

The original also runs as a claude.ai artifact. There, the platform supplies `claude.use("db")` and `local-db.js` steps aside automatically.

## Suggested next steps

1. Split `js/app.js` into modules (`views/`, `data/`, `ui/`), or port it to React/Vite.
2. Add real authentication and per-role access rules.
3. Store real scorecard scores and add score entry to the Manage screen.
4. Add approval for time-off requests.
