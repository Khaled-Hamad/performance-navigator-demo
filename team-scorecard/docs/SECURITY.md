# Security model and evidence

Target: OWASP ASVS 4.0.3 Level 2. This document is **not a certification**.
Unverified controls and release gates are tracked in GO-LIVE.md.

| Asset / boundary | Threat | Implemented controls | Evidence / remaining work |
|---|---|---|---|
| Accounts | Credential stuffing, stolen passwords | Invite-only hashed single-use tokens, Argon2id, allauth throttling, mandatory TOTP/passkeys | Real TOTP Firefox test; WebAuthn device acceptance remains required |
| MFA secrets | Database disclosure | Fernet encryption through allauth adapter; environment-only rotation keys | `accounts/mfa.py`; production requires explicit MFA keys |
| Sessions | Theft, fixation, stale privileges | Secure HttpOnly SameSite host cookies; allauth login rotation; idle/absolute timeout; security-version revocation | Permission/security tests; verify at proxy boundary |
| Personal records | IDOR, curious peers | Authorized ORM scopes, deny-by-default actions, independent review even for Ops | Recursive URL/resource-alias role/scope matrix, status/action/stale/forged POST controls; `artifacts/acceptance-inventory.json` binds successful full-run references to source |
| Leave and coaching | Disclosure | Away masking outside independent reviewer/owner scope; private coaching visibility; no assistant identity parameter | HTML/history/CSV/analytics/bearer API controls, private/shared subject-access export and assistant tests; independent privacy/ASVS acceptance remains required |
| Concurrent writes | Lost updates, double approval | PostgreSQL row locks and version comparisons; unique day/slot constraints | Actual PostgreSQL integration tests |
| Web execution | XSS, CSRF, supply-chain scripts | Nonce CSP, no unsafe script execution, escaping, CSRF, local vendor hashes, CSP Alpine, HTMX eval off | Recursive header checks; missing/invalid/valid CSRF controls for every discovered unsafe handler/resource alias; real Firefox and bounded passive ZAP, not a full ASVS audit |
| Notifications | SSRF, repeated sends | Approved HTTPS push hosts, relative links, persistent outbox, channel logs, retries, unique daily delivery | Every calendar/job scenario plus actual PostgreSQL queue duplicate/retry controls; provider delivery is operator-owned |
| Database runtime | SQL privilege escalation | Separate non-owner runtime role, no public CREATE, ORM parameters | Actual restricted NOLOGIN role DML/audit/queue probe with DDL denial; Linux login/bootstrap/container ownership remains unverified |
| Backups | Theft/loss | age-encrypted consistent logical backup; supplied encrypted two-repository pgBackRest WAL/PITR integration and isolated verifier | Actual physical replay, independent-storage outages, retention and measured RPO/RTO remain mandatory operator evidence; logical restore is not PITR |

## Boundaries and configuration

Only the reverse proxy is public. Do not publish the ASGI or PostgreSQL ports.
`X-Forwarded-Proto` is trusted only because Caddy replaces it and the ASGI service
has no untrusted network ingress. Do not reuse this trust setting on a public
ASGI socket. No request-body, query-value or application free-text logging is
allowed. Request logs contain route patterns, IDs, status and duration only.

CSP permits no inline-style exception: `style-src-attr 'none'`. ECharts uses
the tested SVG rendering path; scripts prohibit unsafe-inline and unsafe-eval.
Vendored same-origin allauth scripts do not need an inline exception.

Allauth rate limits and TOTP replay protection use shared PostgreSQL-backed cache,
not per-process memory. Invitation and API limits use transactional counters.
API bearer credentials are accepted only on `/api/v1`; token scopes never widen
the owner's existing record permissions. API credentials are stored hashed.

Backup/MFA/session signing keys belong outside the database and repository.
Production MFA encryption keys must be independent from `DJANGO_SECRET_KEY`.
Rotate newest-first and retain old decryption keys only for the migration window.
Development derives a separate labelled MFA key from the development signing key;
it must never be reused as a production strategy.

## Reporting and response

Report vulnerabilities privately to the deployment owner's security contact.
Do not post employee records, customer information, cookies or credentials in a
public issue. Preserve request/error IDs, not payloads. Follow the breach and
revocation runbooks in OPERATIONS.md. Never disable CSP, MFA, CSRF, TLS validation
or a failing scanner to get a green release.
