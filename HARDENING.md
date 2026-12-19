# App readiness hardening

This branch implements the first security hardening pass from the app-readiness review. It is not a claim that the system is production-certified or CNDP-approved.

## Delivered changes

### Case-scoped evidence access
- Added `Dossier` and `DossierAgent` records.
- Evidence has an explicit `dossier_id`.
- New evidence deposits require a dossier to which the agent is assigned.
- List/detail/consult/export/transfer operations require dossier membership.
- Historical evidence with no dossier remains invisible to operators until an administrator explicitly assigns it.
- Administrators can create dossiers, assign/remove operators and classify historical evidence.

### HttpOnly session cookies
- Added same-origin HttpOnly cookie support for authentication.
- Production profile disables bearer-token input and requires a public HTTPS origin.
- JavaScript no longer stores or displays bearer JWT values.
- Browser key storage uses an IndexedDB-held, non-exportable Ed25519 private key.
- Removed private seed fields and JWT copy/display from the normal UI flows.

### Upload privacy
- Added multipart spool configuration to prevent a spill to container temporary disk below 32 MiB.
- Added a 64-MiB `/tmp` tmpfs and `noexec,nosuid` mount.
- Proxy request buffering is disabled for biometric/evidence uploads.
- Production demo assets are excluded unless an explicit demo profile builds them.

### Demo separation
- Added `docker-compose.demo.yml` for isolated demo assets and account setup.
- Added `VITE_DEMO_ENABLED=false` default build behavior.
- Demo scripts now refuse `APP_ENV=production` and require an explicit password of at least 16 characters.

### Lockout behavior
- Invalid Ed25519 signatures do not increment the account failure counter; they do not let an external client lock a known agent.
- Invalid password/TOTP checks retain account failure accounting for possession-bearing alternative authentication failures.
- Nonces remain consumed on submitted requests and are not reusable.

### Production configuration
- Added `APP_ENV`, `PUBLIC_BASE_URL`, `AUTH_COOKIE_MODE`, `AUTH_ALLOW_BEARER`, and multipart settings.
- Production startup now fails closed if HTTPS/public origin, HttpOnly mode, bearer rejection, liveness, demo assets, and approved retention fields are missing.
- Retention fields are intentionally placeholders. Approved durations and a legal/data-governance review ID must be provided by the responsible organization.

### Let's Encrypt/TLS
- Added `Caddyfile` and `docker-compose.https.yml`.
- Caddy obtains and renews public certificates through Let's Encrypt.
- The certificate is for HTTPS transport only; it is not an authorization or certification under Moroccan law/CNDP.

## Let's Encrypt deployment inputs

The operator must provide:

- `APP_DOMAIN`: public DNS name already pointing to the server.
- `ACME_EMAIL`: responsible email for certificate notices.
- inbound ports `80` and `443`.
- PostgreSQL and application secrets in a protected `.env`.
- all retention variables and governance/formality references in production mode.

Start HTTPS mode after DNS is ready:

```bash
export APP_DOMAIN=your.public.domain
export ACME_EMAIL=security@example.org
export POSTGRES_DB=coffre_preuves
export POSTGRES_USER=coffre
export POSTGRES_PASSWORD='replace-with-a-long-random-password'

docker compose \
  -f docker-compose.yml \
  -f docker-compose.https.yml \
  up -d --build
```

Do not start production mode until the DNS, reverse-proxy, key management, retention, backup and legal/governance inputs are complete.

## Validation performed

- Frontend: 34 tests passed.
- Frontend build: successful.
- Backend Docker suite: 269 passed, 8 skipped, 14 warnings.
- The eight skips are environment/SQLite/PostgreSQL-dependent tests, including the dedicated PostgreSQL test URL.
- Backend Docker image: builds successfully.
