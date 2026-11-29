# Team ScoreCard and Performance Navigator

| Project | Source | Browser |
| --- | --- | --- |
| Team ScoreCard | [Django app and setup guide](team-scorecard/README.md) | Self-hosted; not deployed here |
| Performance Navigator | [Classic demo](navigator/) | [Open the classic demo](https://khaled-hamad.github.io/performance-navigator-demo/) |
| Performance Navigator for Next.js | [Next.js demo](navigator-next/) | [Open the Next.js demo](https://khaled-hamad.github.io/performance-navigator-demo/next/) |

Both demos use fictional data. Their sign-in screens simulate roles, not real
authentication. Choose **Manager** or **Employee**; do not enter real credentials
or employee data. The two versions share browser storage on the same origin.

The Django app is separate from the demos. Follow its [setup guide](team-scorecard/README.md)
and [release checklist](team-scorecard/docs/GO-LIVE.md) to run it. It does not
require Node.js, Next.js, or GitHub Pages.

The Next.js demo uses the classic demo's markup, styles and browser logic, so
both versions behave the same. From `navigator-next/`, use Node.js 22+:

```sh
npm ci
npm run dev
```

Open [localhost:3000](http://localhost:3000/). Use `npm run build` to generate a
static export in `navigator-next/out/`. For a subpath deployment, set
`NAVIGATOR_BASE_PATH` before building (the public site uses
`/performance-navigator-demo/next`). Only demo exports are served by Pages.

The repository combines source snapshots, not the original private Git histories,
local configuration, databases, or validation artifacts.
