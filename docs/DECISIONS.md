# Packaging decisions

- The existing public demo repository hosts audited snapshots of both projects,
  without importing either private Git history or changing source repository
  visibility. A demo-only publishing branch keeps the original Pages URL and
  keeps Django source out of the website.
- The standalone Next.js demo uses `next` for the App Router and static export.
- `react` and `react-dom` render and hydrate the Next.js demo shell. They are
  not dependencies of the classic demo or the Django application.
- Both demos use the same classic markup and browser assets. The Next.js build
  copies those files rather than maintaining a second implementation.
