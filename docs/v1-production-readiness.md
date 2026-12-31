# VersaToolbox V1 production readiness

**Release is blocked.** The local Render configuration is prepared, but the
current Git checkout contains private or generated material, the published
Pillow version still has an advisory, and there has been no Linux or isolated
PostgreSQL execution. No cloud resources, connections, migrations, commits,
pushes, or deployments were performed in this phase.

## Repository and security gates

- The release guard reported **154 paths**. This includes the tracked SQLite
  database, a report screenshot, a legacy uploaded PDF, a generated PDF under
  an app static directory, a media CSV and 149 indexed bytecode files. Removing
  a file from a later snapshot does not make it private in earlier Git history.
  Keep the original database and uploads under restricted access. Review the
  publication and retention history before approving a sanitized snapshot or
  a source-only release repository. Avoid running `collectstatic` against the
  current checkout for deployment. The local smoke collection explicitly
  excluded the generated PDF. The guard also rejects private or generated
  files before the Render build starts.
- The released lock audit checked 53 entries with pip-audit 2.10.1. Its only
  advisory was CVE-2026-137940 on Pillow 13.0.0. The upstream advisory marks
  13.1.0 as fixed, while PyPI still showed 13.0.0. The app has no `ImageMath`
  call sites. Keep the upgrade gate open, then lock a compatible published
  patch and repeat the audit and image regressions.
  [Upstream advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9),
  [PyPI releases](https://pypi.org/project/pillow/).
- Bandit 1.9.4 scanned 6,308 application and utility lines, excluding tests
  and migrations. It initially identified the Cricket provider HTTP transport.
  The client now restricts requests to the expected HTTPS feed hosts,
  rejects redirects, and retains a bounded streamed response. A live request
  succeeded afterwards. The final scan returned four low-severity findings:
  three around a fixed read-only Git subprocess and one around the guarded
  local-development signing-key fallback. Code Guardian's native heuristics
  completed. External Guardian adapters were unavailable.
- Detect-secrets 1.5.0 scanned 350 text files and returned 12 candidates, all
  fixtures, examples, template input attributes or the development signing-key
  fallback. The additional redacted pattern scan searched 359 text files.
  A narrow Git history search found two matching revisions, including the
  previously identified historical Django signing key. Rotate any key that
  used that value, remove it from secret fallbacks and invalidate existing
  sessions where applicable. Rotate deployed credentials if an exposure review
  confirms they were shared, and audit seeded or historical admin accounts.
  These scans do not cover all formats, ignored files or exposure history.
- The production settings require a secret from the environment, explicit
  hosts, HTTPS redirects, secure cookies, a positive HSTS lifetime and a
  PostgreSQL URL. Django's deployment check reported W005 and W021 because
  HSTS subdomain coverage and preload are opt-in. Review every hostname
  before enabling these policies. Neither is required for the tested
  service hostname to receive HSTS.

## Render configuration

`render.yaml` describes one free Singapore web service, with auto-deploy
disabled, Python 3.12, Poetry 2.5.3, and no Render database or persistent disk.
The initial Gunicorn configuration uses one synchronous worker and a 60-second
timeout. Its access log records method, path without query string, status
and duration. Keep reset links and private result URLs out of shared logs
and validate the platform's own logging separately. Render Free is a hobby
or pilot tier. Render documents spin-down, ephemeral local storage, quotas,
and a free configuration of 512 MB and 0.1 CPU. Review usage limits and
billing settings to maintain the ₹0 target.
[Free service limits](https://render.com/docs/free),
[Blueprint reference](https://render.com/docs/blueprint-spec).

Set these values in Render's environment UI:

| Variable | Value |
| --- | --- |
| `DJANGO_SETTINGS_MODULE` | `utility.production` |
| `DJANGO_DEBUG` | `False` |
| `DJANGO_SECRET_KEY` | A fresh strong random value stored only in the environment. |
| `DJANGO_ALLOWED_HOSTS` | Exact Render-assigned hostname and any approved custom host, comma separated, without scheme or path. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Approved HTTPS origins, including the scheme and with no trailing path. |
| `DJANGO_TRUST_X_FORWARDED_PROTO` | `True` behind Render's HTTPS proxy. Confirm proxy behavior before exposing the application. |
| `DJANGO_SECURE_HSTS_SECONDS` | `31536000` in the Blueprint. |
| `VERSATOOLBOX_DATABASE_POOLED_URL` | A dedicated application-role **pooled** connection string from the approved Neon database, with `sslmode=verify-full`. |
| `VERSATOOLBOX_TEMP_ROOT` | `/tmp/versatoolbox-studio` on the ephemeral filesystem. |

Secure session and CSRF cookies and HTTPS redirects default on in production.
Leave `VERSATOOLBOX_TEMP_RETENTION_SECONDS` at 1,800 or lower it where
needed. The defaults include a 10 MiB combined upload cap, 100 PDF pages,
20 million pixels per image, a 40-million combined conversion pixel bound,
50 MiB output, and a 30-second image batch budget. The middleware rejects
declared oversized multipart requests before parsing. Features also enforce
their own limits. Request processing should not rely on an untested maximum
file finishing within the Gunicorn timeout.

Exact build and start commands:

```sh
bash scripts/render-build.sh
poetry run gunicorn --config gunicorn.conf.py utility.wsgi:application
```

The build checks the release checkout, validates the Poetry lock, installs the
main dependency group, and runs offline `collectstatic` with the compressed
manifest backend. The worker start command refuses to run with pending
migrations and does not apply them. Render Free lacks a pre-deploy migration
command. `GET /healthz/` checks liveness without database or provider calls;
database readiness is a separate startup and rollout check.

## Neon and database procedure

Choose the intended Singapore branch and database in Neon Console. Copy the
pooled connection for the app and the direct connection for an approved
operator session. Change `sslmode=require` to `sslmode=verify-full`; keep
`channel_binding=require` where supported. Use the DNS hostname, firewall
restrictions where available, and a least-privilege application role. The
application asks libpq to use the system root store and validates the
certificate hostname. Django uses a short connection lifetime, with
`CONN_MAX_AGE=0` and server-side cursors disabled for transaction pooling.
There is no second in-process pool. Psycopg 3.3.11 loaded the binary backend
with libpq 18.4 locally. That confirms driver loading, not a TLS handshake,
pooler behavior or PostgreSQL migration portability.
[Secure Neon connections](https://neon.com/docs/connect/connect-securely),
[Neon transaction pooling](https://neon.com/docs/connect/connection-pooling).

Use an isolated **non-production** PostgreSQL server with TLS, or an explicitly
approved Neon test branch, before attempting production. Keep test URLs out
of Git and shell arguments. For the Bash migration rehearsal, supply the
direct test URL through a silent prompt in a dedicated shell:

```sh
read -r -s -p 'Direct URL for the approved isolated PostgreSQL database: ' VERSATOOLBOX_DATABASE_DIRECT_URL
printf '\n'
export VERSATOOLBOX_DATABASE_DIRECT_URL
export DJANGO_SETTINGS_MODULE=utility.admin_settings
poetry run python manage.py migrate --plan
poetry run python manage.py migrate --noinput
poetry run python manage.py migrate --check
poetry run pytest -q subscriptions trips calories_tracker food_explorer tests/test_studio_temp_files.py
unset VERSATOOLBOX_DATABASE_DIRECT_URL
```

Use an isolated PostgreSQL role allowed to create the pytest test database.
Seed synthetic records and verify payment confirmation, money and nutrition
Decimal totals, local-date boundaries, duplicate constraints and competing
writes in separate connections. Then repeat appropriate read/write operations
through the pooled URL, checking TLS and the connection limit. Never point
pytest at the production branch. Automated tests use isolated SQLite settings.

### Backup and rollback

1. Before any approved data transfer or cleanup, take a consistent SQLite
   backup using SQLite's backup API with the source opened read-only. Verify
   `PRAGMA integrity_check` on the copy, compare row counts and preserve an
   encrypted copy of private historical media separately. Keep credentials,
   private archives, and exports outside the release checkout and artifact.
   From the repository, with an unused destination in a restricted folder:

   ```sh
   python -c 'import sqlite3,sys; from pathlib import Path; out=Path(sys.argv[1]); assert not out.exists(); src=sqlite3.connect("file:db.sqlite3?mode=ro",uri=True); dst=sqlite3.connect(out); src.backup(dst); assert dst.execute("PRAGMA integrity_check").fetchone()==("ok",); dst.close(); src.close()' /private/backups/versatoolbox.sqlite3
   ```
2. Before a production migration, take a verified direct-connection backup
   with a compatible `pg_dump`, using restricted `PGPASSFILE` permissions
   and libpq environment settings with full TLS verification. With those set,
   run `pg_dump --format=custom --no-owner --no-acl --file="$BACKUP_FILE"`.
   Validate the archive with `pg_restore --list "$BACKUP_FILE"`, restore it
   into a separately approved empty recovery database and verify counts and
   key workflows. Applying migrations creates schema; a SQLite data
   transfer is a separate approved operation with reconciliation.
3. Run `migrate --plan`, `migrate --noinput`, then `migrate --check`
   with the approved production direct connection during a write freeze
   and only after backup and restore verification. Start the app using the
   pooled role and check HTTPS, liveness, static assets, login, and a
   protected database-backed workspace.
4. For a failed rollout, stop new writes and roll back to the last approved
   Render revision only if its schema is compatible. If the schema or
   records are incompatible, restore the pre-release backup into a new
   recovery database, verify it, then switch the application environment
   to its pooled endpoint before restarting. Preserve the failed database
   for investigation. Reconcile writes made after the backup before
   restoring service.

## Compatibility, measurements and functional checks

No usable Linux runtime, Docker, or PostgreSQL server was available on the
Windows workstation. Gunicorn, Linux file leases, PostgreSQL TLS and
transaction behavior, and actual Render resource use remain release gates.
On an authorized Linux host, repeat the build and run Gunicorn with the
approved isolated database, then exercise near-limit image/PDF files,
oversized rejection, interrupted streams, expiry and overlapping requests.
Measure worker peak RSS, CPU and request latency under a 512 MB cap and
Render's CPU allocation. Repeat with a sleeping or slow test database.

On Windows, real production WSGI settings passed host checks, liveness,
HTTPS redirect and HSTS, secure CSRF cookies, gzip and immutable hashed
WhiteNoise assets, and private URL rejection. The build guard rejected this
checkout as designed. An independent manifest collection produced 175
entries with the historical generated PDF explicitly excluded.

| Isolated Windows workload | Result |
| --- | --- |
| Django and URL startup | 648.70 ms |
| Image resize, 20 timed requests | 39.78 ms p50, 40.92 ms p95, 796.88 ms process CPU |
| Six-page PDF to ZIP, 20 timed requests | 20.16 ms p50, 22.05 ms p95, 406.25 ms process CPU |
| Mixed concurrent file and workspace requests | 149.6 MiB process high-water RSS, 281.25 ms process CPU, 1,164.62 ms wall |

These are workstation results, not Render capacity measurements. The prior
privacy run included larger concurrent browser uploads. See
[Studio retention and measurements](studio-file-privacy.md).

The 12 workspace workflows are mapped in the
[Phase 2 verification report](v1-closure-and-refinement.md). This phase reran
the regression suite, added production guards, decoded a QR Studio PNG using
an independent reader, and probed the live providers. ESPN returned 38 matches
and a scorecard in 2.39 seconds. TheMealDB returned 10 rendered recipe cards
in 6.27 seconds. These are one-off observations. Native browser image
scanning depends on browser support and a physical camera was outside local
verification.

Final verification passed 175 tests with 76% combined line and branch
coverage, Django's normal system check and migration consistency check,
and Poetry's lock consistency check.

DOCX conversion now displays an unavailable state before users select
files on Linux. Export to PDF in Word or LibreOffice first. Headless
LibreOffice is a possible alternative, but the Debian amd64 core without
GUI alone is about 103 MiB installed, before Writer, fonts and related
dependencies. There is no measured Linux conversion time, memory or fidelity,
so no new converter or infrastructure is included.
[Debian headless LibreOffice package](https://packages.debian.org/bookworm/editors/libreoffice-core-nogui).

Studio outputs keep the temporary retention policy. Render Free can erase its
filesystem on restart or spin-down. Text error reports work in production.
New report screenshots are disabled because their durability cannot be
guaranteed, and older files remain preserved locally. The current account
model has no profile image field requiring object storage. A durable
attachment requirement needs a separate decision, with private access and
retention controls.

## Actions requiring approval

1. After verified private backup, prepare a reviewable clean release snapshot
   without the indexed private material, and decide whether a separate
   source-only repository is necessary to avoid publishing historical data.
2. Authorize a Linux environment and an isolated PostgreSQL endpoint for
   compatibility testing. Approve the patched Pillow lock when the package
   is published and the security gates have been reviewed.
3. Separately authorize the direct production connection, backups and any
   migration or existing-data transfer.
4. Approve the clean source snapshot and exact repository destination before
   Git operations. Then approve creating the Render service, setting
   environment secrets in Render, and manually deploying the reviewed
   revision. Smoke-test and observe it with auto-deploy still disabled.
