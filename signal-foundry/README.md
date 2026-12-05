For the current production-hardening release and first-batch activation, follow [OUTREACH.md](OUTREACH.md).

# SignalFoundry / TenderSignal

## WHAT THIS IS

A working, single-application MVP for commercial-cleaning tender intelligence. It reads genuine UK procurement notices, stores the original OCDS, explains deterministic customer matches, renders customer digests, and supports manually approved corporate outreach.

**Sending is off by default.** The console provider works without credentials. The example customer and prospects use reserved domains and cannot receive live SMTP mail even when sending is enabled. No billing, AI service, scraping, or customer accounts.

## ARCHITECTURE

Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, Pydantic Settings, httpx, Jinja2, SQLite / PostgreSQL. One web application and explicit scheduled commands.

```text
Official OCDS APIs → source adapters → Tender + original JSON
                                             ↓
Customer + configurable Vertical → deterministic Match + reasons
                                             ↓
                                customer digest / delivery ledger

Researched CSV → Prospect → corporate verification → Campaign preview
                      → individual approval → eligibility + suppression → send
```

- `app/services/procurement/`: independent source fetching, bounded pagination, defensive normalization, and ingestion.
- `app/services/matching/`: weighted scoring and latest-procurement lifecycle checks.
- `app/services/email/`: text/HTML digests, delivery claims, console/SMTP/Microsoft Graph providers and production test gate.
- `app/services/outreach/`: CSV import, eligibility, approval, suppression, campaign sends.
- `app/services/companies_house/`: authenticated company profiles and rate-limit cooldown.
- `app/routers/`, `app/templates/`, `app/static/`: public pages and session-protected admin.
- `app/jobs/`, `scripts/`: command-line jobs, local setup, seed, and daily pipeline.
- `alembic/versions/`: explicit, versioned schema migration. Starting the server never silently creates tables.
- `tests/`: synthetic fixtures based on the observed official API shapes; tests require no live APIs.

All stored timestamps are UTC. Digest scheduling uses `Europe/London` by default. Contract value preferences are GBP; unknown/non-GBP amounts are explained and are not silently converted.

## LOCAL SETUP

Open a terminal **inside the `signal-foundry` directory**. Python 3.12 or newer must be installed.

Windows PowerShell:

```powershell
cd C:\Users\richp\ThoughtSnapLabs\thoughtsnap-app-engineer\signal-foundry
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python scripts/setup_local.py
alembic upgrade head
python scripts/seed_cleaning_vertical.py
uvicorn app.main:app --reload
```

Do not copy over an existing `.env`. `setup_local.py` fills only missing/blank `SECRET_KEY` and `ADMIN_PASSWORD`, with random local values, and never prints them. Open `.env` privately to read the generated password; username is `admin`. The file is ignored by Git and Docker.

If PowerShell blocks activation, use the virtual environment's executables directly; no execution-policy change is needed:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/setup_local.py
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe scripts/seed_cleaning_vertical.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

macOS / Linux:

```bash
cd signal-foundry
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python scripts/setup_local.py
alembic upgrade head
python scripts/seed_cleaning_vertical.py
uvicorn app.main:app --reload
```

Public page: <http://127.0.0.1:8000/>. Admin: <http://127.0.0.1:8000/admin>. Health: <http://127.0.0.1:8000/health>.

## ENVIRONMENT VARIABLES

Use `.env` locally; use environment variables or a secret manager when deploying. Restart the web server after changes. CLI jobs read settings on every invocation.

| Variable | Default / purpose |
| --- | --- |
| `APP_ENV` | `development`; any other value requires strong admin credentials and HTTPS public URL |
| `DATABASE_URL` | `sqlite:///./signal_foundry.db`; accepts `postgresql+psycopg://…`, `postgresql://…`, `postgres://…` |
| `SECRET_KEY` | Generated locally; 32+ characters required outside development |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | `admin`, generated password; 16+ password characters in production |
| `PUBLIC_BASE_URL` | `http://127.0.0.1:8000`; used in unsubscribe links; set the real HTTPS origin before live outreach |
| `ADMIN_NOTIFICATION_EMAIL` | Optional inbox notified when a new lead is stored |
| `COMPANIES_HOUSE_API_KEY` | Optional; absent credentials leave prospects in `REVIEW_REQUIRED` |
| `EMAIL_PROVIDER` | `console`, `smtp` or `graph` |
| `SEND_ENABLED` | `false`; master switch for customer/prospect transmission; the explicit internal test is separate |
| `CUSTOMER_DIGEST_SEND_ENABLED` | `false`; additional switch for customer digests |
| `SMTP_HOST`, `SMTP_PORT` | Server and port, default port `587` |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | SMTP credentials |
| `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME` | Verified sending address; name defaults to `Thought Snap Labs \| TenderSignal` |
| `SMTP_SECURITY` | `starttls` or `ssl`; encrypted transport required |
| `OUTREACH_MAX_PER_RUN` | `20`, hard bound per manual run and initial campaign |
| `MIN_OUTREACH_DAYS_TO_DEADLINE` | `7`; minimum time remaining for cold outreach |
| `OUTREACH_TEST_EMAIL` | Internal test recipient; falls back to `SMTP_FROM_EMAIL` |
| `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET` | Microsoft Graph application credentials for the existing Microsoft 365 sender |
| `OUTREACH_DELAY_SECONDS` | `15`, between live outreach attempts |
| `MATCH_THRESHOLD` | `75`, initial customer threshold; editable per customer |
| `FTS_LOOKBACK_DAYS`, `CF_LOOKBACK_DAYS` | `3`; overlap protects against missed/repeated releases; increase after downtime |
| `PROCUREMENT_MAX_PAGES` | `100` per source; hitting the cap is reported as incomplete, never success |
| `REQUEST_TIMEOUT` | `45` seconds per HTTP request |
| `DIGEST_TIMEZONE`, `DIGEST_MAX_ITEMS` | `Europe/London`, `10` |
| `MINIMUM_DEADLINE_HOURS`, `FUTURE_MAX_DAYS` | `24`, `90`; short deadlines blocked; future notices require a published response deadline |
| `SCORE_WEIGHTS`, `SCORE_BANDS` | Optional JSON objects overriding the full defaults in `app/config.py` |
| `CORPORATE_TYPES`, `GENERIC_PREFIXES`, `PERSONAL_EMAIL_DOMAINS` | Optional JSON arrays overriding conservative outreach rules |

Scoring defaults: CPV +75, title phrase +25, description phrase +15; combined subject evidence capped at 75. Geography +10 or −25 if coverage is unconfirmed, SME +10, fitting published value +5, excluded phrase −40, inactionable deadline −30. Final scores are clamped 0–100. Exclusions and value mismatches also block recommendations; no industry evidence scores zero. Bands: excellent 90–100, strong 75–89, possible 60–74. Keywords alone cannot manufacture a high-confidence recommendation. A new vertical needs only database/admin configuration.

## RUN DATABASE MIGRATIONS

```powershell
alembic upgrade head
alembic check
```

The default SQLite file is created automatically. For PostgreSQL, point `DATABASE_URL` to an existing database and run the same migration. Back up the database before future schema upgrades. Do not delete the delivery or suppression tables between runs.

## SEED DATABASE

```powershell
python scripts/seed_cleaning_vertical.py
```

Idempotently creates the cleaning vertical, Demo Cleaning Ltd (`demo@example.com`), and three fictional prospects. The demo customer includes UK-wide coverage to demonstrate matching; change it to Wales/South West in Customers for a regional service. Seed does not fabricate procurement data or approve/send outreach.

## START SERVER

```powershell
uvicorn app.main:app --reload
```

Sign in at <http://127.0.0.1:8000/admin>. Navigation: Dashboard, Tenders, Matches, Customers, Prospects, Campaigns, Suppression, Runs. Edit vertical phrases and CPVs through **Dashboard → Edit vertical rules**. All admin mutations require authentication and a CSRF token. Sessions expire after eight hours. Login and lead submission have simple per-process throttles.

## RUN PROCUREMENT INGESTION

```powershell
python -m app.jobs.ingest
```

Uses both official APIs without an API key:

- [Find a Tender OCDS releases](https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages): `updatedFrom`, `updatedTo`, and returned `links.next`.
- [Contracts Finder OCDS search](https://www.contractsfinder.service.gov.uk/Published/Notices/OCDS/Search): `publishedFrom`, `publishedTo`, and returned `links.next`.
- [Government publication policy and identifiers](https://www.gov.uk/government/publications/open-contracting).

No stages filter is applied, so awards/cancellations can invalidate older tender matches. Both release and compiled-record packages are understood. Source identity uses `(source, ocid, release_id)` because FTS documents release identifiers as unique within a procurement process. Repeat ingestion updates changed normalization without duplicate releases. Pagination is restricted to the official HTTPS host; rate-limit responses end that source attempt without premature retry. Runs capture incomplete sources as `PARTIAL` and keep successful records. A failed or partial CLI run exits nonzero for scheduler visibility.

Notices classified `OPEN` or relevant `FUTURE` with a response deadline over 24 hours away can be recommended. Awarded, cancelled, expired, missing-deadline and unknown-status notices remain searchable but are excluded. We conservatively use the latest release per procurement; partial releases without enough current bidding information are not recommended. Buyer headquarters are not treated as the delivery location.

Original source fields stay in `raw_json`. Non-standard `Infinity` tokens sometimes emitted by FTS are retained as strings so JSON also works in PostgreSQL. Official data remains public and is attributed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

## RUN MATCHING

```powershell
python -m app.jobs.match
```

Then open **Matches** or **Customers → Preview digest**. Matches explain their CPVs, phrases, geography, values and deadlines. Digest rendering rechecks current preferences and lifecycle status.

## RUN DAILY PIPELINE

```powershell
python scripts/run_daily.py
```

Runs ingestion, matching, and customer digests. Cold campaigns are never included. If every procurement source fails, or matching fails, customer sending is skipped. Partial ingestion still allows useful results from the other source and returns a nonzero exit status.

To run only digests:

```powershell
python -m app.jobs.daily_digest
```

The example customer is processed at or after 06:00 Europe/London. Dry runs print the full email without marking opportunities delivered. The admin preview is read-only and does not send anything.

Delivery is deduplicated per customer/procurement even if a new release arrives. Canonical opportunities link source/OCID histories and explicit buyer/procurement references, with a conservative cross-source fingerprint fallback; distinct lots remain separate. Historical delivery claims remain effective. It is not a fuzzy entity-resolution system; substantially different publisher wording may still need human review.

Unique delivery claims are committed **before** SMTP handoff. SMTP cannot guarantee exactly-once delivery after a crash or timeout; uncertain `SENDING`/`FAILED` records are intentionally held and never automatically retried. Reconcile them against your provider logs before a deliberate database correction. This favours avoiding duplicate mail over silent retries.

## IMPORT PROSPECTS

```powershell
python scripts/import_prospects.py data/sample_prospects.csv
```

Or **Prospects → Add or import prospects**. Required UTF-8 CSV header:

```csv
company_name,company_number,website,email,coverage_regions,source_url,service_categories,notes
```

Keep company numbers as text (including leading zeros). The importer validates every row before writing, normalizes email case, skips existing addresses, requires a research source URL and never approves or sends. Maximum 5,000 rows per import / 2 MB web upload. No real prospect data is committed.

**Verify with Companies House** uses [official HTTP Basic authentication](https://developer.company-information.service.gov.uk/authentication) and the [company profile endpoint](https://developer-specs.company-information.service.gov.uk/companies-house-public-data-api/reference/company-profile/company-profile). Active supported corporate types with matching legal names are verified; mismatched names or unavailable credentials require review. Unincorporated or inactive entities are not approved. Rate-limit cooldown is respected; run one verification worker in this MVP.

Manual verification requires a permitted corporate type and recorded evidence of active legal status and the business inbox. Named and personal-provider addresses are blocked in this release. Registry verification does not grant manual approval. An administrator cannot override rejected or known unincorporated prospects through the approval form.

## ENABLE EMAIL

For the existing Railway service, follow the Microsoft Graph setup and mandatory internal test in [OUTREACH.md](OUTREACH.md). SMTP below is only for hosts that allow it. Configure your verified sender and externally reachable `PUBLIC_BASE_URL`, and monitor replies.

```dotenv
EMAIL_PROVIDER=smtp
SMTP_HOST=your-smtp-host
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USERNAME=your-smtp-username
SMTP_PASSWORD=your-smtp-password
SMTP_FROM_EMAIL=your-verified-address
SMTP_FROM_NAME=Thought Snap Labs | TenderSignal
PUBLIC_BASE_URL=https://your-real-domain
SEND_ENABLED=false
CUSTOMER_DIGEST_SEND_ENABLED=false
```

These are placeholders, not credentials. Set `CUSTOMER_DIGEST_SEND_ENABLED=false` if only manual outreach should be enabled. SMTP acceptance is recorded as SENT; it is not a claim of inbox delivery. Enter bounce/complaint/replied-no suppressions manually; this MVP does not receive provider webhooks. Console rendering can contain contact details, so protect local logs. Marketing and customer delivery tables are separate; disable a customer's digest in Customers to stop the requested service.

## SEND FIRST APPROVED CAMPAIGN

1. Keep `SEND_ENABLED=false` for your first walkthrough.
2. Import researched corporate prospects with their evidence URLs.
3. Verify through Companies House, or independently verify a corporate body using **Independent corporate approval** and record evidence. Do not approve sole traders or uncertain corporate status.
4. **Campaigns → Create and preview candidates**. The default proof-first copy contains one relevant real tender and an unsubscribe link; the original introductory template is secondary.
5. Review each candidate and choose **Approve this message**. Blocked candidates stay blocked until eligibility is resolved.
6. Click **Render approved outreach (dry run)**. Messages print to the server console, remain APPROVED, and are not transmitted.
7. Configure the provider and HTTPS origin, then run the explicit internal test from the campaign. It must record `TEST_SEND_PASS` before enabling `SEND_ENABLED`. Deploy the variable change, refresh/review the campaign, and click **Send approved outreach**. No prospect receives a message until these gates pass.

Each attempt checks eligibility and permanent suppression immediately before provider handoff. No force-send bypass exists. GET or one-click POST to `/unsubscribe/{random-token}` suppresses immediately and requires no login; link scanners can therefore unsubscribe a recipient, which is the conservative behaviour requested. In-flight SMTP handoffs cannot be recalled. Replies saying “no” go into **Suppression → REPLIED_NO**.

Maximum 20 attempts/run and initial campaign, 15 seconds between live attempts. SENT, SENDING, UNKNOWN, FAILED and SUPPRESSED messages cannot be re-approved through the UI. Imported records never trigger automated campaigns.

## RUN TESTS

```powershell
python -m pytest -q
ruff check .
ruff format --check .
alembic check
```

The suite exercises both adapters, pagination, source isolation, normalization, lifecycle changes, scoring, duplicate release/delivery protection, SMTP gates, company verification, manual approval, suppression, unsubscribe, admin authentication/CSRF, lead forms, CSV import, and fresh migrations. Fixtures are synthetic examples of the live API structures, with dates shifted relative to the test clock.

In a restricted Windows agent sandbox, Python's asyncio loopback socket may be blocked. Run the tests from an ordinary PowerShell terminal; do not change application security settings to work around that environment restriction. If the sandbox temporary directory is unwritable, pass `--basetemp=.runtime/pytest-local` from this project directory.

## DEPLOYMENT NOTES

The application lives in `signal-foundry/` inside the Engineering OS repository. The repository-root `render.yaml` targets that directory, and GitHub workflows live at the repository root in `.github/workflows/`. If extracting a standalone repository, also copy the workflows and adjust their working directories and the Blueprint `rootDir`.

The free pilot uses one Railway web service with an external Neon Free PostgreSQL database in Frankfurt. Set the Railway service root to `/signal-foundry`, use the supplied Dockerfile, override its start command to `python scripts/start_hosted.py`, set `PORT=8000`, and route the generated HTTPS domain to port 8000. Enable Serverless (sleep on idle), use one replica, limit memory to 0.5 GB and CPU to 1, and configure `/health` as the health check. Set production environment variables from the table above; generate strong `SECRET_KEY` and `ADMIN_PASSWORD` values and store them only in the host secret settings. Keep email sending off. Railway Free is usage-limited; check [Railway pricing](https://railway.com/pricing) and account credits before deploying.

The optional root `render.yaml` provides the same app configuration for Render Free, also in Frankfurt. Render provides HTTPS and sleeps after inactivity; a first visit can take about a minute. Its local filesystem is disposable. Neon holds all customer records, matches, delivery history and suppressions. Free plans have usage limits; this is a pilot setup. See [Render Free](https://render.com/docs/free) and [Neon pricing](https://neon.com/pricing).

Create the Blueprint from the pushed root `render.yaml`, supply the Neon connection string as the secret `DATABASE_URL`, review the plan, and approve it. The Blueprint generates a stable session secret and admin password, sets the HTTPS origin from Render, and disables automatic deploys and email transmission. `scripts/start_hosted.py` refuses SQLite, applies migrations, idempotently seeds the cleaning vertical and reserved demo customer, then starts one Uvicorn process on the host's `PORT`. It does not import example prospects or fetch tenders during startup. Use only one web instance; larger deployments need coordinated migrations and shared throttling.

After deployment, open `/admin` with username `admin`. Read the generated `ADMIN_PASSWORD` privately on the service's Environment page. The hosted password differs from the local `.env` password. Verify `/health`, login, a fresh tender ingestion, matching and persistence after a restart before inviting pilot users.

`hello@thoughtsnaplabs.com` remains the Thought Snap Labs sender. Railway Free/Trial and Render Free block SMTP, so the existing SMTP provider cannot send from either web service. The mailbox uses Microsoft 365. The HTTPS Microsoft Graph provider is implemented; mailbox credentials and authorization must be configured, and the production internal test must pass before enabling outreach. See [the production pilot guide](OUTREACH.md). See [Railway outbound networking](https://docs.railway.com/networking/outbound-networking). Sending remains disabled. No mailbox password or application credential is included in this repository.

Docker:

```powershell
docker build -t signal-foundry .
docker volume create signal-foundry-data
docker run --rm --env-file .env -e DATABASE_URL=sqlite:////app/data/signal_foundry.db -v signal-foundry-data:/app/data signal-foundry alembic upgrade head
docker run --rm --env-file .env -e DATABASE_URL=sqlite:////app/data/signal_foundry.db -v signal-foundry-data:/app/data signal-foundry python scripts/seed_cleaning_vertical.py
docker run --rm -p 127.0.0.1:8000:8000 --env-file .env -e DATABASE_URL=sqlite:////app/data/signal_foundry.db -v signal-foundry-data:/app/data signal-foundry
```

For a web host plus GitHub scheduled jobs, use **one durable shared PostgreSQL database**, not local SQLite files on ephemeral runners. Apply migrations once as a deployment/release step and seed intentionally. Set `APP_ENV=production`, a stable strong `SECRET_KEY`, strong `ADMIN_PASSWORD`, and the actual HTTPS origin. Put a TLS reverse proxy in front of Uvicorn. Keep the first deployment to one web worker and one scheduled job; login throttles and Companies House cooldown are process-local. Back up the full database, including permanent suppressions and delivery history, and restrict who can access it. Docker/PostgreSQL hosting must be smoke-tested in its actual deployment environment; the supplied local acceptance is SQLite/Windows.

`tendersignal-tests.yml` runs pytest, Ruff and migration checks on push/PR. `tendersignal-daily.yml` runs at 06:30 UTC Monday–Friday and supports manual dispatch, with concurrency protection. Configure repository **secret** `TENDERSIGNAL_DATABASE_URL` and **variable** `TENDERSIGNAL_PUBLIC_BASE_URL` to use the hosted database and HTTPS origin. The workflow generates temporary, job-only session/admin settings; the hosted admin password and session secret are never needed by GitHub. Run the workflow manually once and verify new tenders/matches in the hosted admin, then set **variable** `TENDERSIGNAL_DAILY_ENABLED=true` to enable scheduled refreshes. Schedules run only from the default branch. No database backup is placed in Actions artifacts or caches. The workflow refuses ephemeral SQLite.

Optional SMTP settings for a runner that permits SMTP use the same `TENDERSIGNAL_` prefix: secrets `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and variables `EMAIL_PROVIDER`, `SMTP_PORT`, `SEND_ENABLED`, `CUSTOMER_DIGEST_SEND_ENABLED`. Sender defaults to `hello@thoughtsnaplabs.com`. Sending switches default false and remain independent of the daily refresh switch. GitHub schedules can be delayed and use UTC; choose customer digest hours no later than the job time, or run the same command hourly on your host when customers need different delivery hours. Check the repository's Actions allowance before enabling the schedule.

The privacy page uses the provided `hello@thoughtsnaplabs.com` contact. Before inviting users, confirm processor locations and retention in that page. No registered address has been invented. Leads/prospects older than 90 days need the documented manual retention review; suppression must be retained. Email authentication (SPF/DKIM/DMARC) belongs in your provider/domain setup.
