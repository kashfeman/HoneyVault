# HoneyVault

**Intelligent Fake Data to Catch Insider Threats**

A university Information Security demonstration using synthetic decoy documents.
Stack: Python 3.12, Flask, Jinja2, HTML5, CSS3, vanilla JavaScript; SQLite and Flask-SQLAlchemy.

## Current status: Milestone 11.2 historical detection context

The authenticated application on **port 5001** provides secure employee CSV/TXT
access, administrator synthetic document/decoy management, genuine document audit
records, deterministic detection, persistent alerts and administrator review.
Its dashboard, Security Alerts and Event History use SQLite records. Document
contents and account identities are synthetic; recorded operations are genuine.
Signals require human review and never establish malicious intent.

**Port 5000 remains a public, unprotected frontend preview**, with explicitly
fictional metrics, alerts and events. It has no database connection, authentication,
audit collection, detection or persistent review. Never enter account passwords
there. The authenticated **Demo document library** also remains a labeled,
read-only presentation example; use **Document management** for real inventory.

The sections for earlier milestones below describe their historical boundaries.
The Milestone 10 section describes detection and alerts. The Milestone 11.2
section supersedes earlier recovery, replay and migration details.
No existing database is reset or seeded at startup. Default rules require explicit
setup. Existing documents, accounts, audit records and rule settings are preserved.

## Delivery guide

See the [QA report](docs/FINAL_QA_REPORT.md), [5–8 minute demo script](docs/DEMO_SCRIPT.md)
and [delivery checklist](docs/DELIVERY_CHECKLIST.md) for verification and handover.

### Installation and local run

Use Python 3.12 and Node.js 22 or later for the JavaScript checks. From the project
root in PowerShell, install the Python dependencies:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

For an **existing installation**, keep its existing database and private document
files. Set `DATABASE_PATH` only if that installation uses a non-default database;
the default is `instance/honeyvault.sqlite3`. Set the same private `SECRET_KEY`
used previously (at least 32 characters), then run:

```powershell
$env:HONEYVAULT_ENV = "development" # local HTTP only
.\.venv\Scripts\python.exe run.py
```

Open `http://127.0.0.1:5001` and sign in with an existing account. Never paste a
password or signing key into documentation. Changing the signing key invalidates
existing sessions. The development setting disables Secure cookies for local HTTP;
other environments require HTTPS. Configuration is read from environment variables;
`.env` is not loaded automatically.

If `/` and `/login` return 503 while `/health` returns 200, check the server's
startup output: a missing or shorter-than-32-character `SECRET_KEY` prevents
authenticated routes from running. Stop the server, provide the existing private
key in the same terminal, and restart it. For localhost HTTP, also set
`HONEYVAULT_ENV` as shown above so the browser can send the session cookie. Do not
print the key or generate a replacement if you need to preserve existing sessions.
Set `DATABASE_PATH` in that terminal only when the installation uses a non-default
database; a different database can contain different accounts and records. Do not
run initialization or migration commands merely to troubleshoot this 503.

For a **new, empty installation only**, in a separate project directory with its
own `instance` directory, generate and securely retain a private `SECRET_KEY`, then
run the following before starting the application. These commands are not a reset procedure for an
existing installation. Account creation prompts for passwords; there are no default
credentials. Create synthetic documents in the administrator interface afterward.

```powershell
$env:HONEYVAULT_ENV = "development"
$env:SECRET_KEY = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
# Save this key securely for subsequent runs without displaying it publicly.
.\.venv\Scripts\python.exe -m flask --app app:create_app init-db
.\.venv\Scripts\python.exe -m flask --app app:create_app init-detection-rules
.\.venv\Scripts\python.exe -m flask --app app:create_app create-user --username demo.admin --role admin
.\.venv\Scripts\python.exe -m flask --app app:create_app create-user --username demo.employee --role employee
.\.venv\Scripts\python.exe run.py
```

Do not run initialization or seeding merely to start an existing installation.
For an older database, back up both the database and private files first, identify
the missing schema and follow the explicit Milestone 11.1/11.2 migration instructions
below. Startup does not migrate data. Never assume `init-db` upgrades existing
tables. The public port 5000 preview is separate and uses fictional data.

### Provisioning additional local accounts

Administrators can use **Employee accounts** in the protected dashboard to create,
deactivate and reactivate employee accounts. Deactivation revokes their sessions;
reactivation requires a fresh sign-in. These controls do not change administrator
accounts or roles. Account changes record the acting administrator and action in
the audit log; the current audit schema does not identify the target account.

An authorized operator with access to the configured installation can create
multiple employee or administrator accounts using the existing CLI. Confirm that
the terminal points to the intended database and uses the existing configuration
before running either command; these commands add accounts to that database.

```powershell
.\.venv\Scripts\python.exe -m flask --app app:create_app create-user --username example.employee --role employee
.\.venv\Scripts\python.exe -m flask --app app:create_app create-user --username example.admin --role admin
```

Choose unique usernames and enter each password at the hidden confirmation prompt;
do not put passwords in command arguments. Usernames accept 1–80 letters, digits,
dots, underscores or hyphens, and passwords must contain 12–1024 characters. Both
roles use the same sign-in page. Creating an administrator is a privileged local
operator action. Public registration creates pending employee requests only.

### Employee registration and approval

Signed-out visitors can choose **Create Employee Account**, submit a username and
password, and wait for administrator approval. Pending and rejected accounts
cannot sign in. An administrator reviews requests on **Employee accounts** and
approves or rejects each request. Approved employees can sign in; deactivation
revokes sessions and reactivation requires a new sign-in. Administrator-created
employees continue to work. Account decisions record the acting administrator;
the existing audit schema does not record the target account. Registration is
rate-limited in process memory and is intended for a controlled local demo.

For an existing database, the registration table requires an **explicit additive
migration**. Stop Flask first. Back up the database and private document directory
before proceeding. The example below uses the default SQLite path; if your installation
uses `DATABASE_PATH`, replace the source with its actual path. It creates a uniquely
named backup with SQLite's backup API, including committed WAL data:

```powershell
$env:HV_REGISTRATION_BACKUP = Join-Path (Get-Location) ("instance/honeyvault-before-registration-" + [guid]::NewGuid().ToString('N') + ".sqlite3")
.\.venv\Scripts\python.exe -c "import os, sqlite3; from pathlib import Path; p=Path('instance/honeyvault.sqlite3').resolve(); s=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True); d=sqlite3.connect(os.environ['HV_REGISTRATION_BACKUP']); s.backup(d); d.close(); s.close()"
# Only after confirming the backup succeeded and DATABASE_PATH targets the intended database:
.\.venv\Scripts\python.exe -m flask --app app:create_app init-employee-registration
```

Copy the existing `instance/documents` directory to a separate backup location as
well (or back up your configured private storage directory). The migration may be
run again to verify its schema; it preserves existing account flags. Restart Flask
with the existing signing key and database configuration, open Employee accounts,
and test registration with a fictional account. Until migration, registration
submissions and the employee-account page cannot use the missing table. Fresh
installations initialized with the current `init-db` include it automatically.

### Features and presentation sequence

The application includes administrator and employee accounts, role restrictions,
synthetic document and decoy management, employee preview and download, audit
history, rule-based detection, alert investigation and review, rule settings,
severity and activity summaries, and durable detection recovery with historical
decision context. Display times use the `Asia/Karachi` time zone (currently PKT;
historical daylight-saving timestamps can show PKST); stored timestamps and
explicit UTC filters remain UTC.

For a presentation, use only fictional accounts and content. The steps below
intentionally create genuine audit records and may generate alerts:

1. Sign in as an administrator. Show Overview, Alert Severity and Recent Events,
   then Document Management and the separately labeled example library.
2. Create an active synthetic internal decoy document. Explain its classification
   to the audience without displaying private account credentials.
3. In a separate browser session, sign in as an employee; preview and download the
   document. Explain that employee access is restricted by document status and
   sensitivity, and that document actions are audited.
4. Return to the administrator session. Open Security Alerts, investigate the
   decoy alert and its evidence and decision context, then mark it reviewed. Show
   Event History and the updated dashboard summaries.
5. Show Detection Rules and the detection recovery status. If demonstrating edits,
   archiving or reactivation, use the synthetic document and explain that these
   actions change the demonstration inventory. Sign out of both sessions.

### Delivery checklist and limitations

- [ ] Confirm both roles can sign in and sign out, and that employee access to
  administrator routes is denied.
- [ ] With synthetic content, check create, edit, archive, reactivate, preview and
  download; confirm audit entries, detection, investigation and review.
- [ ] Check navigation, charts, PKT timestamps, empty states, keyboard focus and
  table usability at desktop and mobile widths in a real browser.
- [ ] Check detection recovery status and maintain backups of the database and
  private files. Recovery is an explicit bounded CLI operation, not a background
  worker; see Milestone 11.1/11.2 below before retrying or replaying events.
- [ ] Run the Python and JavaScript tests described below in isolated test storage.

```powershell
$env:DATABASE_PATH = Join-Path $env:TEMP ("honeyvault-unused-" + [guid]::NewGuid().ToString("N") + ".sqlite3")
$testTemp = Join-Path $env:TEMP ("honeyvault-tests-" + [guid]::NewGuid().ToString("N"))
.\.venv\Scripts\python.exe -m pytest -q --basetemp $testTemp
node --test tests/test_admin_interactions.cjs tests/test_document_views.cjs tests/test_navigation.cjs
```

Run these in a separate terminal: the temporary `DATABASE_PATH` remains set in that
terminal until changed or removed. Test fixtures use isolated databases and storage.

Historical snapshots cannot reconstruct context that was never recorded. Explicit
current-policy replay can produce different decisions from historical evaluation.
Detection uses fixed UTC windows and can miss a burst split across window boundaries;
alerts are leads for human review, not proof of intent. There is no external alert
notification or automatic recovery worker. The in-memory login rate limiter is
process-local, and this local university demonstration is not a production security
or deployment system. Keep private files and backups protected.

## Milestone 10: real rules, alerts and investigations (historical)

This historical section supersedes earlier statements that detection and alerts are
unimplemented. Later milestones add schema and change recovery and replay; use the
delivery guide and Milestone 11.2 instructions for the current behavior. At Milestone
10, no schema migration or dependency change was required: the existing
`DetectionRule`, `Alert`, `AuditEvent` and `alert_events` tables are reused. Startup
does not create tables, install rules, evaluate history or change existing records.
For a legacy database missing tables, `init-db` creates missing tables only.

### Setup and run (existing local workspace, PowerShell)

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:HONEYVAULT_ENV = "development"  # HTTP localhost only; production keeps Secure cookies
# Set a private signing key if this terminal does not already have one.
if (-not $env:SECRET_KEY) { $env:SECRET_KEY = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))" }
# Explicit, non-destructive opt-in: adds missing default rules; preserves existing settings.
.\.venv\Scripts\python.exe -m flask --app app:create_app init-detection-rules
.\.venv\Scripts\python.exe run.py
```

Use the existing database, documents and accounts. Do not run reset or document
seed commands for this milestone. A fresh installation needs `init-db` and local
accounts via `create-user --username demo.admin --role admin` and
`create-user --username demo.employee --role employee` before rule setup. Account
creation prompts for passwords and rejects duplicates; no default password exists.
Changing the signing key invalidates existing browser sessions. Production and
unspecified environments retain Secure cookies and require HTTPS for login.

### Rules and evidence

| Default rule ID | Qualifying genuine employee outcomes | Threshold / UTC window | Severity |
| --- | --- | --- | --- |
| `decoy-access` | Successful preview or download of a decoy | Every event, individually deduplicated | High |
| `repeated-access` | Successful previews/downloads of the same document by the same employee | 5 / 300 seconds | Low |
| `repeated-denied` | Denied preview/download attempts with validated existing document references, across documents | 3 / 300 seconds | Medium |
| `download-burst` | Successful downloads by one employee, across documents | 10 / 300 seconds | Medium |

Window rules use **fixed, epoch-aligned UTC intervals**, start inclusive and end
exclusive. Adjacent windows do not combine; this is not a rolling-window detector.
Repeated denied access includes known inaccessible/archived/unsupported documents.
Unknown IDs, missing files, unavailable/error outcomes, listings, administrator
document operations and review actions do not trigger these rules. Actor IDs and
timestamps come from server authentication and audit recording. HEAD requests
currently count like GET requests, matching the existing document audit behavior.

Administrators can edit enabled state, severity (Low/Medium/High), threshold
(1–100) and interval (10–86400 seconds) at `/dashboard/detection-rules`. Decoy
threshold must remain one; its window field is unused. Rule kinds and identifiers
are fixed. Setup preserves existing configurations, including disabled rules.
Unsupported legacy parameter structures/severities are retained but not executed.
Up to 100 rules in identifier order are displayed/evaluated. No arbitrary code,
SQL, regular expressions or external services are accepted as rules.

An alert uses a stable UUID derived from rule plus qualifying event (decoy), or
rule/actor/document-scope/window (threshold rules). A unique primary key and SQLite
conflict handling prevent duplicates on concurrency and replay. Alert creation and
evidence links commit together. Threshold evidence retains the first qualifying
threshold-sized sample, up to 100 events; later events in that window do not append
duplicate alerts. Alert severity, explanation and creation time are preserved;
later rule edits do not rewrite existing alerts.

Genuine document auditing commits **before** detection. Audit persistence failure
still blocks document delivery with a generic 503. Detection persistence failure
rolls back the alert transaction, retains the genuine event and logs a generic
replay-required message; it does not block an otherwise authorized response.
There is no background retry worker. After diagnosing a failure, explicitly retry
a bounded UTC range, without editing or deleting audit history:

```powershell
# Choose the actual UTC interval containing the failed demonstration operation.
.\.venv\Scripts\python.exe -m flask --app app:create_app replay-detection --mode current --since 2026-11-16T00:00:00Z --until 2026-11-17T00:00:00Z
```

Replay accepts at most 10000 document outcomes per invocation; narrow the interval
if necessary. Each event's alerts commit together; interrupted replay can be run
again safely. Replay evaluates current enabled rules, actor roles and document
classification, which are not immutable historical snapshots. It can generate
new signals for older genuine events; use an intentional interval. Normal startup
never backfills history.

### Administrator workflow and routes

| Route | Behavior (administrator only) |
| --- | --- |
| `GET /dashboard` | Actual total/unreviewed alerts, severity counts, recent real document outcomes, four-hour chart groups over the last 24 UTC clock hours through now |
| `GET /dashboard/alerts` | Real alert search (`q`), exact `severity` and `status` filters, newest-first pagination |
| `GET /dashboard/alerts/<uuid>` | Investigation: rule, actor, document, explanation, UTC creation time, linked evidence and review history |
| `POST /dashboard/alerts/<uuid>/review` | CSRF-protected, idempotent Reviewed transition and atomic `alert.review` audit event |
| `GET /dashboard/events` | Read-only real history; `q`, `action`, `outcome`, `actor`, `document`, `start`, `end`, `page` filters |
| `GET /dashboard/events/<uuid>` | Event details with links to related alerts |
| `GET/POST /dashboard/detection-rules` | Validated rule configuration; POST requires CSRF and records `rule.update` |
| `GET /dashboard/document-activity` | Existing bounded document-only history, with event detail links |

List results and investigation evidence use 25 rows/page, capped at page 1000.
Event details show at most 100 related alerts. Search uses bound parameters and
escaped literal wildcards. `start`/`end` use UTC `YYYY-MM-DDTHH:MM`; end includes
that whole minute. Unknown references receive generic 404s. Employees receive
403s on administrator pages; anonymous users are redirected to login. No event
edit/delete endpoint exists. Reviews cannot change original evidence. Investigation
notes and reopening reviewed alerts are not implemented.

### Repeatable university demonstration and manual checks

1. Run rule setup and the port 5001 application above. Use two separate browser
   profiles: sign in as the existing administrator and employee respectively.
2. Administrator: Document management → Create synthetic document / decoy. Enter
   `University exercise.txt`, category Planning, type TXT, classification Decoy,
   sensitivity Internal, status Active; confirm synthetic data and submit.
   Save its UUID. No existing document, including notebook.txt, needs alteration.
3. Employee: open Documents. The new item appears as an ordinary document with
   no decoy or sensitivity label. Preview it. The server records `document.preview`
   and evaluates enabled rules. A single new decoy-access alert should result.
4. Administrator: Security alerts → filter High / Unreviewed, or search the saved
   document UUID. Open the new alert and follow its linked genuine audit event.
   Verify actor, document, UTC time and explanation. A signal is not proof of intent.
5. Mark as Reviewed. Refresh: status persists. Event history → action `alert.review`
   shows the actual administrator and links back to the alert. Repeating the POST
   does not add another review event. Downloading the decoy is a new operation
   with its own evidence and decoy alert; refreshing the preview is also a new event.
6. Verify administrator-only settings and alert/history URLs return 403 in the
   employee profile, while anonymous navigation redirects to login. Missing IDs
   remain generic 404s. Confidential/Restricted/archived documents stay inaccessible
   through employee listings and direct preview/download URLs.
7. Check the administrator dashboard's counts against the filtered alert table.
   Its recent events and activity bars now reflect database outcomes. For contrast,
   `python scripts/preview_frontend.py` serves only fictional fixtures on port 5000.
   Never enter real credentials there.

### Automated verification and limitations

```powershell
# Every invocation uses a new writable directory; do not delete earlier test artifacts.
$focusedTmp = Join-Path $PWD ("generated/pytest-focused-" + [guid]::NewGuid().ToString("N"))
.\.venv\Scripts\python.exe -m pytest tests/test_detection.py tests/test_audit.py tests/test_auth.py -q --basetemp $focusedTmp
$fullTmp = Join-Path $PWD ("generated/pytest-full-" + [guid]::NewGuid().ToString("N"))
.\.venv\Scripts\python.exe -m pytest -q --basetemp $fullTmp
node --test tests/test_admin_interactions.cjs tests/test_document_views.cjs tests/test_navigation.cjs
git diff --check
```

Tests use isolated SQLite files and private roots, including rollback, concurrency,
replay, validation, authorization, content confidentiality and the complete demo
workflow. The development database and its genuine history are not test fixtures.
Milestone 10 verification: **230 passed, 35 subtests passed** in the full Python
suite; **5 JavaScript tests passed**. Focused audit/auth/detection verification
passed 88 tests; the added dashboard aggregation and updated preview-isolation
regressions also passed individually. An obsolete authenticated fixture-history
expectation found in the first full run was corrected; the complete rerun passed.
`git diff --check` passed. Read-only logical fingerprints confirmed that the
existing development documents, accounts, 30 audit records and detection/alert
tables were unchanged. Interactive browser review remains a manual step above.

This is a local rule demonstration, not a production monitoring service or
tamper-proof forensic store. There is no OS/browser surveillance, ML, streaming,
email notifications, automatic investigation or background retry. Database/host
administrators can alter SQLite. Actor/document names, roles, classifications and
rule metadata are current records; only event references, timestamps/outcomes and
alert explanations/severities are persisted as recorded facts. Success means an
authorized response was prepared, not that a human read or fully downloaded it.
Fixed windows can miss bursts spanning boundaries. Multiple independently
qualifying rules can generate distinct alerts for the same event. Explicit replay
may evaluate historical activity using changed configuration/classification.

## Milestone 7: authenticated local application (historical)

Port **5001** runs real login and role checks. Port **5000** remains the separate,
public, unsecured frontend demonstration; never enter account passwords there.
The authenticated app reuses the design but shows accurate authentication notices.
Employee documents are synthetic database records; administrator metrics, alerts
and events remain presentation fixtures.
No document CRUD, monitoring, rule evaluation or persistent review is implemented.

From the repository root in PowerShell (Python 3.12):

```powershell
# Only create .venv if it does not already exist.
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:HONEYVAULT_ENV = "development"
# Generate a private session-signing key in this terminal; this prints no secret.
$env:SECRET_KEY = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
.\.venv\Scripts\python.exe -m flask --app app:create_app init-db
.\.venv\Scripts\python.exe -m flask --app app:create_app seed-demo-documents
.\.venv\Scripts\python.exe -m flask --app app:create_app create-user --username demo.employee --role employee
.\.venv\Scripts\python.exe -m flask --app app:create_app create-user --username demo.admin --role admin
.\.venv\Scripts\python.exe run.py
```

The account commands prompt for hidden passwords twice. Choose unique local demo
passwords of 12-1024 characters; no password CLI option or seed credentials exist.
This historical setup predates employee registration described above. Usernames allow 1-80 letters, digits, dots, underscores and
hyphens. Duplicate usernames are rejected without changing existing accounts.
Use only fictional account identities. No accounts are automatically created.
`init-db` also adds the new `auth_session` table to an existing Milestone 6 database
without changing prior tables or records.

Open http://127.0.0.1:5001/login. Employees land at `/employee`; administrators
land at `/dashboard`. Anonymous workspace requests redirect to `/login` without
copying the original query into a URL. The `next` parameter is deliberately
ignored. Authenticated users with the wrong role receive a safe 403; admins do
not inherit employee workspace access. Roles and active status are reloaded from
the database on every request. No username, password or session token is added
to redirect URLs. Use fictional searches because library GET filters appear in
browser history and development access logs.

| Route | Access and behavior |
| --- | --- |
| `GET /health` | Public process liveness |
| `GET/POST /login` | Real login form; POST requires CSRF |
| `POST /logout` | Authenticated, CSRF-protected logout; GET is rejected |
| `GET /` | Redirect to login or the account's role landing page |
| `/employee`, `/employee/documents`, `/employee/documents/<id>` | Employees only; sanitized fictional data and escaped content |
| `/dashboard`, `/dashboard/documents`, `/dashboard/documents/<id>` | Administrators only; fictional data |
| `/dashboard/manage-documents[/<id>]`, `/dashboard/alerts[/<id>]`, `/dashboard/events[/<id>]` | Administrators only; existing presentation demonstrations, no backend operations |

Session cookies contain a signed user ID and opaque random authentication token,
not passwords, hashes or private profile data. A token digest and absolute expiry
are stored in SQLite. Authentication clears prior browser state and creates a new
token; logout deletes its database record and clears the cookie. Replaying the
old cookie after logout fails. Sessions expire after 30 minutes without sliding
renewal or remember-me cookies. Expired database session rows are pruned on the
next successful login. Deactivation blocks both new logins and existing sessions.
Changing the signing key invalidates existing browser cookies.

HttpOnly and SameSite=Lax are always set. Secure cookies are the default;
`HONEYVAULT_ENV=development` explicitly disables Secure for loopback HTTP on port
5001. An HTTPS deployment must omit that override or set `HONEYVAULT_ENV=production`
and supply a durable private random signing key. `.env` is not auto-loaded; do
not commit it. Missing/short keys disable auth/workspace routes with 503 while
health and CLI setup remain available. Security responses avoid internal details;
non-static responses use `Cache-Control: no-store`.

Login POST requests are limited to 10/minute and 50/hour per source IP, including
successful attempts. Invalid usernames, passwords and inactive accounts receive
the same message. Unknown usernames take a dummy password-hash verification path.
The limiter ignores untrusted forwarding headers. Its in-memory counters are
appropriate for this single-process local demonstration: restarts clear them,
multiple workers do not share counters, and distributed attack protection is not
provided. A deployment would need shared limiter storage and an explicit trusted
proxy configuration. Do not expose the Flask development server to the Internet.

Verification from the root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --test tests/test_admin_interactions.cjs tests/test_document_views.cjs tests/test_navigation.cjs
```

`pytest.ini` disables the problematic cache and places temporary databases under
a unique ignored `generated/pytest-<UUID>` directory for Windows. Pytest isolates
runs: reserve it exclusively for tests and do not run simultaneous test processes
using the same base directory. Tests use isolated databases and random ephemeral
passwords and secrets. They never create demo accounts in the working database.

Milestone 7 verification on Python 3.12.10: **61 tests and 35 subtests passed**
with pytest; the standalone frontend unittest suite passed **21 tests**; Node
interaction tests passed **5 tests**. `init-db` succeeded against the existing
local database, `pip check` found no broken requirements, and `git diff --check`
passed. No working-database accounts were created. Browser visual and
assistive-technology checks were not rerun.

## Milestone 6: preserved database foundation

The backend is separate from the public preview. `GET /health` returns
`{"status": "ok"}` as process liveness, not database readiness. Milestone 7 adds
authenticated workspace routes described above; the database foundation remains.

Run these commands from the repository root in PowerShell with Python 3.12:

```powershell
# Create the environment only if it does not already exist.
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask --app app:create_app init-db
.\.venv\Scripts\python.exe run.py
```

Open http://127.0.0.1:5001/health. The runner binds to loopback with debugging
and reloading disabled. Run the unchanged preview in a separate terminal using
`.\.venv\Scripts\python.exe scripts/preview_frontend.py` on port 5000.
Neither service requires the other to run.

The default database is `instance/honeyvault.sqlite3`, resolved relative to the
repository root. `init-db` creates missing parent directories and tables without
dropping tables, deleting records, creating accounts or inserting demo data.
It is safe to repeat. It does not migrate existing table definitions: future
schema changes will require an explicit migration strategy. Application creation
and `/health` do not initialize or connect to the database.

Configuration is read from process environment variables on each factory call.
`.env.example` documents the contract; `.env` is ignored and **not automatically
loaded**. Optional overrides before initialization and startup:

```powershell
$env:DATABASE_PATH = "instance/local-demo.sqlite3"
# Supply SECRET_KEY as shown in the Milestone 7 setup before signing in.
```

`SECRET_KEY` defaults to unset; authentication fails closed with HTTP 503 unless
a private value of at least 32 characters is supplied. See the setup above.
Cookie defaults are Secure, HttpOnly and SameSite=Lax; local HTTP requires the
explicit development environment setting. Never commit secrets or database files.
Keep database overrides under ignored `instance/` (or outside the repository).
`create_app("testing")` uses an isolated in-memory SQLite configuration; tests
instead override the URI with temporary files to verify persistence as well.

Implemented models: `User`, `Document`, `AuditEvent`, `DetectionRule`, `Alert`,
and the `alert_events` supporting association. See the schema in
[architecture](docs/ARCHITECTURE.md). Password helpers use Werkzeug's salted
password hashing; no plaintext password field exists. SQLite foreign keys are
enabled on each connection. Timestamp inputs must be timezone-aware and are
normalized to UTC; reloaded timestamps retain UTC timezone information.

Run all Python tests (including the previous frontend unittest cases) and the
existing JavaScript interaction tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --test tests/test_admin_interactions.cjs tests/test_document_views.cjs tests/test_navigation.cjs
```

Milestone 6 verification on Python 3.12.10: the final run of
`python -m pytest -q -p no:cacheprovider` passed 45 tests and 35 subtests;
the existing unittest suite passed 21 tests; all five Node interaction tests
passed. Cache was disabled after the initial run reported a local cache-directory
permission warning. The root-level `init-db` command succeeded twice, and the
created SQLite file was confirmed ignored by Git. Browser visual checks were
not rerun for this backend-only milestone.

Milestone 7 adds login/logout, sessions, role checks and CSRF protection.
Real document storage/access operations, generation, audit recording, alert
generation and rule evaluation remain unimplemented. The public preview remains fictional and
unprotected; do not expose private records through it.

## Exact local preview commands (PowerShell)

Run from the repository root with Python 3.12:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/preview_frontend.py
```

Skip environment creation if `.venv` already exists. No activation, `.env`, secret,
database setup or seeding is needed. Open http://127.0.0.1:5000/login or
http://127.0.0.1:5000/dashboard. Stop with Ctrl+C. The runner binds only to
127.0.0.1:5000 with debugging disabled; it is a development preview server.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Smoke tests cover page rendering, local assets, demo disclosures, public dashboard
access, table semantics, redirect behavior and exclusion of login inputs from
submission. Browser checks remain manual: inspect at 375px, 768px and 1440px;
tab through controls; use the skip link; open/close the mobile menu with
Enter/Escape; toggle password visibility; scroll the table; and verify navigation
and dashboard access with JavaScript disabled.

## Modular structure

If new routes return 404 while tests pass, stop the old preview in its terminal
with `Ctrl+C` and run the exact command above again. Debug/reload is disabled:
an existing process retains its original Python routes even when templates have
changed. The runner prints its absolute source path, PID and registered admin
routes at startup. It refuses an occupied port instead of allowing a second
Windows preview to reuse port 5000. Use the URL in that fresh terminal; changing
the files alone does not update an already-running server.

Startup regression checks:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_preview_startup.py" -v
```

- `app/__init__.py`: separate backend application factory and `init-db` command.
- `app/config.py`, `extensions.py`, `models.py`: backend configuration and persistence.
- `run.py`: local backend runner on port 5001.
- `app/auth/`, `documents/`, `audit/`, `detection/`, `dashboard/`: existing backend
  package boundaries; auth is implemented, the remaining services are future work.
- `app/templates/layouts/`: base HTML document and dashboard shell.
- `app/templates/components/`: sidebar, brand, headers, badges, demo notice,
  metrics and event-table macros.
- `app/templates/auth/login.html`: optional-input login UI preview.
- `app/templates/dashboard/index.html`: static synthetic dashboard.
- `app/static/css/main.css`: design tokens, components, responsive styles.
- `app/static/js/main.js`: menu and password visibility enhancements.
- `scripts/preview_frontend.py`: isolated preview factory, routes and fixtures.
- `tests/test_preview_frontend.py`: focused standard-library smoke tests.
- `docs/ARCHITECTURE.md`: architecture and future security assumptions.
- `requirements.txt`: Flask, Flask-SQLAlchemy and pytest dependencies.

All frontend assets and fonts are local/system resources, with no CDN, framework,
paid dependency or external request. Semantic landmarks, labels, textual severity,
visible focus outlines, skip navigation and a text alternative for the chart are
included. Navigation stays visible without JavaScript.

## Employee portal and document library preview

The employee experience extends the existing theme and local preview runner.
Open these public routes (no login or role checks):

| Route | Purpose |
| --- | --- |
| `/employee` | Welcome, library summary and recently updated documents |
| `/employee/documents` | Searchable employee library with category and sorting controls |
| `/employee/documents/doc-102` | Example fictional CSV preview |
| `/employee/documents/doc-101` | Example fictional TXT preview |
| `/dashboard/documents` | Library inside the administrator layout |
| `/dashboard/documents/doc-102` | Document preview inside the administrator layout |

The original `/login`, `/dashboard` and root redirect remain available. The login
page and administrator navigation link to the employee preview. Unknown document
references show a 404 page with a library recovery link.

`scripts/frontend_data.py` is the single source of six public document fixtures,
their metadata and text content. These include ordinary working resources and
plausible budget/planning examples. There is deliberately no decoy classification,
sensitivity or authorization field in these records or employee responses.
Administrator library pages use the same public fixtures. The separate Milestone 4
document-management page enriches them with administrator-only presentation labels.

Search matches title, description, category, owner and format (case insensitive).
Apply combines search, category and sort using a GET request against local fixtures;
it works without JavaScript. Example:
`/employee/documents?q=budget&category=Finance&sort=title`.
Sort choices are `newest`, `oldest` and `title`. Reset clears the filters.
JavaScript adds a keyboard-operable card/table view switch; the default card view
works without it. No query or view preference is saved by the application.
Search terms appear in the URL and may remain in browser history; use fictional
queries only. Content is rendered as escaped plain text, including CSV.
There is no artificial loading delay or asynchronous document fetch.

Existing run commands above are unchanged. Run targeted checks:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_employee_frontend.py" -v
node --test tests/test_document_views.cjs
```

Node is optional for the dependency-free view-switch test, and is not needed to
run the preview. No npm installation is required. Python tests verify filtering,
sorting, empty states, public routes, escaped content, unknown references and
absence of classification data in rendered pages.

Manually review the employee home, library and preview at 375px, 768px and 1440px.
Check keyboard navigation, menu Escape behavior, card/table switching, horizontal
table and content scrolling, combined filters, empty results and no-JavaScript
operation. Browser visual and assistive-technology validation is still manual.
Downloads are disabled with an explicit backend-pending explanation. There is no
monitoring, alert generation or persistence; actual server-controlled document
access remains future work.

## Milestone 4: Administrator operations preview

These additions preserve the login, overview, employee portal and public library.
All routes are public demonstrations, with no access protection:

| Route | Preview |
| --- | --- |
| `/dashboard/manage-documents` | Administrator inventory, search, category/format filters, responsive cards and create-decoy dialog |
| `/dashboard/manage-documents/doc-102` | Administrator metadata, escaped content and manage simulation |
| `/dashboard/alerts` | Severity/review summaries, search, severity/status/action and UTC time filters |
| `/dashboard/alerts/ALERT-001` | Authored explanation, temporary review and supporting event timeline |
| `/dashboard/events` | Search, actor/action/outcome and UTC time filters; immutable illustrative history |
| `/dashboard/events/DEMO-008` | Request/response timeline, correlation ID and linked alert |

Use the same runner and environment commands above. Exact launch commands from
the repository root (create `.venv` first if absent):

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/preview_frontend.py
```

Open `http://127.0.0.1:5000/dashboard/manage-documents`,
`http://127.0.0.1:5000/dashboard/alerts`, or
`http://127.0.0.1:5000/dashboard/events`.

`scripts/admin_demo_data.py` is the single source for administrator label overlays,
three authored alerts and eight linked event fixtures. It references the six
public documents from `scripts/frontend_data.py`, without adding classification
fields to those public records. Admin-only assets are loaded by the administrator
layout; employee pages receive neither administrator records nor administrator
scripts. This presentation separation is not authorization: admin URLs are public.
`scripts/admin_preview.py` groups new read-only preview routes in a Blueprint.

Overview counts, severity distribution, recent events and activity bars derive
from the same fixtures. Event totals count requests and responses separately;
the chart groups them into four-hour UTC bins. All timestamps use the fixed
09 November 2026 snapshot. There is no live feed, rule evaluation or logging.
Denied/successful events illustrate outcomes; this preview does not enforce them.
Alerts do not establish malicious intent.

Document forms use native dialog keyboard/focus behavior, required fields and
name validation. Simulated creation/management shows an escaped text confirmation;
it never adds inventory rows, changes metadata or generates files. Cancel/Escape
discards choices. Mark-as-reviewed changes the current page and its reviewed
counter only. Refresh or navigation restores the authored snapshot. Filters use
the fixed snapshot status even after a temporary review. No state is stored in
cookies, local storage, sessions or a database. Queries appear in URLs/browser
history, so use fictional text only.

UTC time filters include both endpoints to minute precision. For example:
`/dashboard/events?outcome=Denied&start=2026-11-09T10:00&end=2026-11-09T15:00`.
Invalid or reversed time bounds show validation messages. Unknown record IDs
show a recovery page. Filtering and detail links work without JavaScript;
management dialogs and temporary review controls require JavaScript and otherwise
remain hidden with an explanatory notice.

Focused validation commands (no new dependencies):

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_admin_frontend.py" -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_preview_frontend.py" -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_employee_frontend.py" -v
node --test tests/test_admin_interactions.cjs tests/test_document_views.cjs
node --check app/static/js/admin.js
```

Node is only needed for optional dependency-free interaction tests. Python checks
cover routes, filters/time bounds, escaping, IDs/count consistency, employee data
separation, recovery pages, linked pages/anchors and rejection of POST requests.
JavaScript tests check temporary review, dialog validation/confirmation and focus
handling using small test doubles; they do not replace native-browser testing.

Manual review remains: desktop/tablet/mobile layouts at 1440/768/375px, native
dialog focus trapping and Escape/cancel, native validation messages, keyboard and
screen-reader operation, horizontal history-table scrolling, filter combinations,
and reset-on-refresh behavior. There are no uploads, downloads, persistence,
real authentication, monitoring, rule evaluation or real audit records.

## Milestone 5: Frontend polish and functional QA

The shared snapshot remains six documents (four sample documents and two decoys),
three alerts (one per severity, one reviewed), eight events and three fictional
actors. The overview, administrator lists and employee library agree. Recent
events now sort by UTC timestamp instead of relying on fixture declaration order.

Keyboard navigation now moves focus into an opened mobile menu and returns it
with Escape. Resizing into the mobile layout preserves a visible focus target.
Document dialogs explicitly wrap Tab/Shift+Tab, retain native modal behavior and
restore focus after cancellation or confirmation. Review simulations also reset
when a browser restores a cached history page; no state is persisted.

Responsive polish adds a scrollable desktop sidebar, clearer two-column mobile
navigation, resilient header/card wrapping and visible table-region focus.
Breadcrumbs use labeled navigation, document detail navigation announces the
current section, and card/table toggles identify the content they control.
Unknown page URLs now show a branded 404 recovery view in the matching workspace,
without echoing exception details or the requested URL. Existing unknown-document
and administrator-record recovery pages remain unchanged.

Lightweight checks:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --test tests/test_admin_interactions.cjs tests/test_document_views.cjs tests/test_navigation.cjs
```

Optional real-browser regression checks use installed Microsoft Edge and Node
22+ only, without npm packages or browser downloads. Start the preview using the
normal command first, then run in another terminal:

```powershell
node tests/browser_frontend.cjs
```

The browser test visits eleven pages at 1440px, 768px and 375px; measures page-wide
overflow; verifies the inventory table/card fallback; checks mobile keyboard
navigation, modal focus/validation, temporary review/reset, and library view
switching; and reports uncaught browser exceptions. History restoration reset is
tested by dispatching a persisted `pageshow` event, not by assuming that the
browser enabled its back/forward cache for a particular navigation.
Use `--screenshots` to save two small images under ignored
`generated/frontend-qa/`. The temporary Edge profile is removed after the test.
Set `HONEYVAULT_EDGE` to an installed Edge executable if it is at a different path.

Milestone 5 verification: 21 Python checks and five Node interaction tests passed.
The exact preview startup command was used for live HTTP verification: 37 valid
page URLs returned 200 and three unknown-page recovery URLs returned 404.
Real-Edge responsive and interaction checks were also run; browser script output
provides the exact per-run pass count. Screen-reader testing and browser engines
other than Edge remain manual. This work adds no real backend security behavior.

## Future backend integration

Preview routes and fixtures are separate from production packages. Future Flask
blueprints can reuse templates and supply view models after implementing real
security controls. Keep business rules and authorization out of templates. Jinja
autoescaping handles dynamic content. Private documents and SQLite belong under
ignored `instance/`; generated demo artifacts belong under ignored `generated/`.
Never put private documents in public static assets.

Planned capabilities include synthetic document generation, controlled previews
and downloads, UTC audit events, role checks, and deterministic explained alerts.
No real employee records, secrets, spyware, macros, hidden tracking or external
monitoring belong in this project. See [architecture](docs/ARCHITECTURE.md).

## Milestone 8: secure employee document library (Usama)

The authenticated employee workspace uses the existing SQLAlchemy `Document`
model. It supports filename/category/format search, exact category filtering,
and deterministic filename ascending/descending, category and format sorting.
There are no document timestamps in this model, so the library does not claim
that records are recently updated. No schema changes or resets are required.

From the repository root, the complete local PowerShell setup is:

```powershell
# Create the virtual environment only if absent.
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:HONEYVAULT_ENV = "development"
$env:SECRET_KEY = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
# Optional separate local database; omit to use instance/honeyvault.sqlite3.
$env:DATABASE_PATH = "instance/milestone8-demo.sqlite3"
.\.venv\Scripts\python.exe -m flask --app app:create_app init-db
.\.venv\Scripts\python.exe -m flask --app app:create_app seed-demo-documents
.\.venv\Scripts\python.exe -m flask --app app:create_app create-user --username demo.employee --role employee
.\.venv\Scripts\python.exe run.py
```

Existing users can skip `create-user`; existing accounts are never overwritten.
Choose a hidden, confirmed local password of at least 12 characters. Open
http://127.0.0.1:5001/login, sign in, then browse `/employee/documents`.
Filter by Finance, search forecast, change the sort, open a preview and download
its CSV. Repeat seeding to verify it reports zero additions. In another terminal:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
# Independent PUBLIC presentation preview, without authenticated downloads:
.\.venv\Scripts\python.exe scripts/preview_frontend.py
```

Pytest uses a unique writable `generated/pytest-<UUID>` directory per run,
preserves prior run artifacts, and closes temporary SQLite engines after tests.
Port 5000 uses its original public fixtures and never reads protected files.
Port 5001 uses revocable Milestone 7 sessions, active-account and exact-role checks.
Do not enter authenticated application passwords in the public preview.

`seed-demo-documents` adds four fictional university examples: handbook, workshop
schedule, forecast and roadmap. The last two are controlled decoy examples in
server-side metadata only. Content contains no actual employee information,
credentials or confidential business data. IDs are deterministic UUIDs; filenames
and categories come from these same database rows. The loader creates no users,
rules, audit events or alerts. It skips existing IDs/storage references and never
replaces existing files, even orphan files. Missing files for existing rows are
not silently recreated; investigate or use a separate empty development database.
Run the loader locally with trusted filesystem access, not through an HTTP route.

Files live under ignored `instance/documents/`, outside public static storage.
Application configuration `DOCUMENT_STORAGE_ROOT` can override this directory
(for example in tests); it must not overlap Flask's static tree.
`DOCUMENT_MAX_BYTES` defaults to 1 MiB per document. Only UTF-8 CSV/TXT content
without NUL bytes is served. Both preview and download validate the same record,
flat storage reference, matching extensions, private-root containment, regular
file status and size. Missing, invalid, denied or unsupported records return the
same generic 404. Symlink files are rejected. URL/query paths are never used to
select filesystem locations. Downloads use sanitized attachment names, correct
text types, `nosniff`, `no-store`, no ETag and no Last-Modified validators.
Previews use Jinja escaping, including for HTML-like file contents.

The shared library access policy permits **active employee accounts** to access
**active CSV/TXT documents with public or internal sensitivity**. Archived,
confidential and restricted records are excluded from listings, totals and
categories and denied on direct preview/download requests. Administrators receive
403 on employee routes; anonymous and deactivated accounts return to login.
Decoy status neither grants nor denies access. There is no per-person/team ACL
in the existing schema: all eligible employees share this library. Employee
presentation dictionaries contain only ID, filename, category, format and preview
text when requested; no ORM objects or private classifications reach templates.
Administrator screens remain separate fixture demonstrations and do not manage
this database-backed employee collection.

Limitations: no upload/edit/delete UI, pagination, per-user grants, file encryption
or malware scanner. Storage and the database must be writable only by the trusted
application/operator; this does not defend against a local administrator replacing
files during a read. Do not provision external or real confidential content.
Milestone 8 originally left document auditing for a later milestone. The current
repository already includes that later server-side recorder, described below;
it is preserved when reviewing the employee library. It stores actor ID, validated
document ID, action, outcome and UTC time without file contents or private paths.
Detection rules and alert generation remain unimplemented. Future detection can
consume those events and server-only decoy metadata.

## Document activity auditing

The authenticated application on port **5001** now writes actual document request
outcomes to the existing `audit_event` table. This section supersedes older
milestone statements that audit capture is still pending. No schema migration,
new model, database reset, reseeding or account recreation is required.

| Request | Stored action |
| --- | --- |
| `/employee` and `/employee/documents` | `document.list` |
| `/employee/documents/<UUID>` | `document.preview` |
| `/employee/documents/<UUID>/download` | `document.download` |

Each matched GET or HEAD request from an authenticated active account creates
one outcome event. ID and UTC time are generated on the server; actor ID comes
from the validated session, not parameters, headers or browser code. An existing
validated document UUID is saved where known; collection requests and unknown or
malformed references use a null document reference. No raw paths, invalid input,
search strings, document contents, credentials, tokens or exception details are
stored. This implementation does not evaluate rules or generate alerts.

Outcomes are `success` (authorized response prepared), `denied` (wrong role or
ineligible document), `unavailable` (missing/invalid reference or unavailable file),
and `error` (other failed operation). The existing generic 403/404 behavior is
preserved, including concealed 404s for document permission failures. Unexpected
exceptions retain normal Flask error handling after an error event is recorded.
Anonymous, expired, deactivated and unmatched-route requests are not attributed
to a user and are not recorded by this authenticated document recorder.

Auditing wraps the server views outside the role guard, including requests made
without JavaScript or UI navigation. The audit transaction commits before a
successful document response is released. Audit persistence failure rolls back
and returns a generic **503**, with no document content or attachment. It writes
a generic operational error to the application log without SQL/exception values.
There is no fallback queue or retry process. A database outage may therefore
block document access and leave an unrecorded attempt; it never intentionally
serves a successful unaudited response.

Administrators open **Document activity** in the sidebar, or visit
http://127.0.0.1:5001/dashboard/document-activity. This page reads recorded
`document.list`, `document.preview` and `document.download` events with no rule
reference. It does not import fixtures, create demo audit rows or fall back to
demonstration data when empty. Search event IDs, actor IDs/usernames, document
UUIDs/filenames, actions and outcomes. Exact action/outcome/actor/document filters
and inclusive UTC start/end minute controls are available. Invalid filters return
a generic 400. Results sort by descending UTC timestamp, then descending event ID.
Pagination returns at most 25 rows, fetching at most 26 to detect another page;
page numbers are restricted to 1–1000. Narrow filters beyond that window. The page
requires an active administrator account; employees receive 403 even when they
supply another actor's ID. There is no employee history endpoint or audit export.

Security Alerts, Alert Severity, Recent Events, Event History and the overview
activity chart continue to show explicitly fictional authored examples. They are
not derived from the new audit records. Port **5000** remains the public frontend
preview: no database writes, authenticated file reads, or recorded activity page.

### Start the existing local application

Run from the repository root in PowerShell. Keep the existing `DATABASE_PATH`
and private `SECRET_KEY` when resuming a configured environment; `.env` files
are not automatically loaded. Do not change databases to enable auditing.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:HONEYVAULT_ENV = "development"
# Generate only if a private key has not already been configured in this terminal.
if (-not $env:SECRET_KEY) {
    $env:SECRET_KEY = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
}
.\.venv\Scripts\python.exe -m flask --app app:create_app init-db
.\.venv\Scripts\python.exe run.py
```

`init-db` only creates missing tables and preserves existing records. On a new
local installation only, use the existing `seed-demo-documents` and `create-user`
commands documented above. Create separate fictional employee/admin accounts if
needed; do not recreate existing accounts or change their passwords for this work.

### Automated verification and manual browser checks

```powershell
# Each invocation uses a new path; do not point --basetemp at existing artifacts.
$auditFocusedTemp = Join-Path (Get-Location) ("generated/pytest-audit-focused-" + [guid]::NewGuid().ToString("N"))
.\.venv\Scripts\python.exe -m pytest -q tests/test_audit.py tests/test_documents.py::test_previews_downloads_and_metadata_confidentiality tests/test_auth.py::test_role_boundaries_and_all_admin_routes --basetemp "$auditFocusedTemp"
$auditFullTemp = Join-Path (Get-Location) ("generated/pytest-audit-full-" + [guid]::NewGuid().ToString("N"))
.\.venv\Scripts\python.exe -m pytest -q --basetemp "$auditFullTemp"
node --test tests/test_admin_interactions.cjs tests/test_document_views.cjs tests/test_navigation.cjs
git diff --check
```

Plain `python -m pytest -q` also selects a unique writable directory under ignored
`generated/` through `tests/conftest.py`; explicit `--basetemp` is respected.
Temporary SQLite connections are closed after tests. No command above deletes
previous artifacts, resets the working database or operates on Git branches.

1. In an employee browser session, sign in at `/login`, open the library, preview
   a document and download it. Repeat a direct URL request with JavaScript disabled.
2. In a separate browser profile/private session, sign in as an administrator and
   open Document Activity. Verify the employee ID, real document UUID, UTC time,
   list/preview/download actions and success outcomes; refresh to see new rows.
3. Search by actor or document UUID, filter actions/outcomes and UTC minutes, and
   use Next/Previous when more than 25 matching outcomes exist.
4. As an administrator, request a known `/employee/documents/<UUID>` URL. It must
   return 403 and add a denied outcome attributed to that administrator. As an
   employee, request a nonexistent canonical UUID: expect 404 and an unavailable
   outcome with no validated document reference. Do not modify document records
   or remove files for manual testing; isolated pytest cases cover those failures.
5. As an employee, visit `/dashboard/document-activity?actor=<another-user-ID>`:
   expect 403. Signed out, expect a login redirect. Confirm Security Alerts/Event
   History/overview charts still identify their data as fictional demonstrations.

Limitations: SQLite records are not tamper-proof or externally verified. Server
clocks must be correct. A success records response preparation, not proof of file
reading or completed network transfer. GET refreshes and HEAD requests count as
separate operations; listing does not produce one event per displayed document.
Actor/document IDs are stored, but displayed names reflect current database values
rather than immutable historical name snapshots. Retention, signed evidence,
anonymous monitoring, automatic refresh, exports, detection, real alerts and
investigations are not implemented. Concurrent new rows can shift offset pages;
use date filters for a more stable review window. Substring searches may scan the
local audit table despite bounded returned rows. No existing records are purged.

## Milestone 9: administrator document and decoy management (Kashaf)

The repository already provided revocable sessions, exact role checks, CSRF,
private CSV/TXT reads, employee access, CLI demo seeding and genuine document
activity auditing. Administrator inventory/details were fixture-backed and their
management dialog only simulated changes. On port **5001**, the existing inventory
and detail endpoints now use `Document` rows and new server-rendered management
forms. Port **5000** retains the independent public fixture demonstration.
No existing tables, users, documents, files or audit events are reset or migrated.

| Route | Behavior |
| --- | --- |
| `GET /dashboard/manage-documents` | Real administrator inventory, filtered and paginated |
| `GET /dashboard/manage-documents/<UUID>` | Administrator metadata and bounded private-file preview |
| `GET /dashboard/manage-documents/new` | Synthetic document/decoy creation form |
| `POST /dashboard/manage-documents/new` | Generate private file and create row plus audit event |
| `GET /dashboard/manage-documents/<UUID>/edit` | Current metadata/status form |
| `POST /dashboard/manage-documents/<UUID>/edit` | Update metadata/status plus audit event |

Every route requires an active administrator session. POSTs retain the existing
global CSRF protection. Employees receive 403, and anonymous/inactive accounts
return to login (stale CSRF tokens can first receive 400). Unknown and invalid
UUIDs return safe 404s. No public management API, delete endpoint or upload exists.

Creation generates fixed fictional server-authored content for the selected TXT
or CSV format. Normal documents and decoys use the **same templates**; no hidden
label is embedded in file contents. Administrators supply only a safe display
filename (at most 80 characters), one of Finance/Operations/People/Planning,
classification normal/decoy, public/internal/confidential/restricted sensitivity,
and active/archived status, with an explicit synthetic-use confirmation. Do not
put real information or classification hints in filenames. Filenames must have a
matching extension and a simple ASCII stem; separators, traversal, control
characters, unsupported formats and reserved Windows names are rejected. Unknown,
duplicate or protected form fields and file uploads are rejected server-side.
Creation defaults to **archived**. Complete bytes are staged under the private
root within `DOCUMENT_MAX_BYTES`, flushed and synced, then atomically published
under a fresh UUID storage filename without overwriting any existing entry.
No submitted filename or filesystem path selects the storage location.

Metadata editing can rename the display filename, change category, classification,
sensitivity and status. File bytes, storage reference, format and document ID stay
unchanged. Archive/reactivate provides lifecycle control without deleting audit
references or files. A version digest and conditional database update reject stale
edits with 409; reload and review before resubmitting. The digest is not an audit
signature. Missing/unsafe files display a safe preview-unavailable notice while
metadata remains manageable. No fake creation date is invented: the unchanged
schema does not record document creation timestamps.

The inventory supports literal filename/UUID search, category/format/classification/
sensitivity/status filters and deterministic filename/ID ordering, 25 records per
page with a maximum page of 1000. Private storage references are never rendered,
even in administrator forms. Real classifications and sensitivity appear only in
protected administrator metadata views. Employee views retain their allowlisted
presentation dictionaries and existing active public/internal CSV/TXT policy;
archived/confidential/restricted records remain unavailable. Decoy classification
does not grant access or alter the employee-facing presentation.

Successful creation and metadata changes append `document.create` and
`document.update` to the existing `AuditEvent` table using the current administrator
ID and server UTC timestamp. The event and document database changes commit in
the **same transaction**; audit/database failure rolls back and returns generic
503. Events store no contents, private paths or before/after security metadata.
Document Activity includes these actions alongside existing genuine employee
outcomes. The employee recorder remains unchanged. Administrator metadata reads
and unsuccessful management writes are not newly audited by this milestone.
Handled creation failures remove only the current operation's staging file and
any provisionally published file whose filesystem identity still matches. Existing
legitimate files, historical orphans and other operations' files are preserved.
There is no storage sweep or historical orphan cleanup. See the reliability and
access-policy verification section below for failure boundaries.

Navigation keeps **Document Activity** linked to its existing recorded activity
page. **Alert Severity (Overview)** and **Recent Events (Overview)** are explicitly
labeled dashboard section shortcuts. Their underlying charts and event rows remain
fictional; no duplicate pages or detection features are added. The separate
administrator fixture library is labeled **Demo document library**. Fixture alert/
event document links use fixture previews rather than pretending their `doc-101`
references are real database records.

### Run and verify

From the repository root in PowerShell, preserve your existing `DATABASE_PATH`
and signing key. No reseeding or account recreation is required for this feature.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:HONEYVAULT_ENV = "development"
if (-not $env:SECRET_KEY) {
    $env:SECRET_KEY = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
}
.\.venv\Scripts\python.exe -m flask --app app:create_app init-db
# Only if a local administrator account does not already exist:
.\.venv\Scripts\python.exe -m flask --app app:create_app create-user --username demo.admin --role admin
.\.venv\Scripts\python.exe run.py
```

Open http://127.0.0.1:5001/login, sign in as an administrator and choose Document
management. Generate an archived normal document and a decoy, inspect their real
UUIDs, then edit status/sensitivity. Use a separate employee session to verify
active internal/public files are available without classification metadata, and
archived/restricted files return 404. Check Document Activity for create/update
rows and retained prior history. Open two edit tabs and submit one before the
other to verify the stale form receives 409. Use filters/Next/Previous and confirm
the dedicated Alert Severity and Recent Events pages and their links work.

```powershell
$managementTemp = Join-Path (Get-Location) ("generated/pytest-management-" + [guid]::NewGuid().ToString("N"))
.\.venv\Scripts\python.exe -m pytest -q tests/test_management.py tests/test_auth.py::test_role_boundaries_and_all_admin_routes --basetemp "$managementTemp"
$managementFullTemp = Join-Path (Get-Location) ("generated/pytest-management-full-" + [guid]::NewGuid().ToString("N"))
.\.venv\Scripts\python.exe -m pytest -q --basetemp "$managementFullTemp"
node --test tests/test_admin_interactions.cjs tests/test_document_views.cjs tests/test_navigation.cjs
git diff --check
```

Limitations: no arbitrary file authoring/upload/replacement, downloads for admins,
delete/purge, bulk operations, storage quota, historical metadata snapshots or
management-failure audit stream. Duplicate display filenames are allowed; UUIDs
identify records. Repeated creation requests can create separate records; no
idempotency token is implemented. Filesystem permissions must restrict the private
root to the trusted application/operator. SQLite/file creation is not a single
atomic resource transaction; abrupt termination, power loss or cleanup permission
failures may still require operator review. Handled rollback cleanup is described
below. No new schema,
real detection, alerts or investigations are implemented. Existing audit data is
not tamper-proof, and audit names reflect current document/user names.

## Milestone 9 verification: employee policy and reliable creation

Employee eligibility is independent of classification:

| Record state | Employee library and direct preview/download |
| --- | --- |
| Active + Public/Internal + CSV/TXT, Normal or Decoy | Listed; file access also requires valid private storage/content |
| Active + Confidential/Restricted | Excluded; direct access returns generic 404 |
| Archived, regardless of sensitivity/classification | Excluded; direct access returns generic 404 |
| Anonymous, expired or inactive account | Requires sign-in |
| Administrator requesting employee-only routes | 403 under the existing exact-role policy |

Both `library_data()` and `get_document()` use the same SQL eligibility query.
Query parameters and guessed/manipulated IDs cannot override stored sensitivity,
status or role. Employee DTOs contain only the permitted public fields and escaped
preview text. A visible decoy has no classification marker, sensitivity label,
storage reference or detection metadata in its HTML, attachment headers or bytes.
Administrator inventory now explicitly explains these restrictions. Listing
eligibility is not a promise that a backing file exists or passes validation.

An active Confidential decoy such as the reported `notebook.txt` is intentionally
excluded: Confidential sensitivity, rather than Decoy classification, is the
reason. To intentionally expose an authorized fictional test decoy, an
administrator may use its Edit metadata form to select **Active** and **Internal**
(or Public), retain **Decoy**, confirm synthetic use and submit. This is a deliberate
policy change by the administrator; the verification/fix never changes notebook
metadata automatically. Inspect the current stored values, rather than relying
on an older screenshot. Use port **5001**, clear library filters and refresh when
checking visibility; port 5000 is a separate fixed public preview.

Administrator creation uses the existing private root and database schema:

1. Create a unique operation-owned `.hv-create-*.tmp` file inside that root.
2. Write the full generated bytes, flush, `fsync` and close it before publication.
3. Flush the new Document and success AuditEvent within the existing SQLite
   transaction, detecting database key/reference collisions before publication.
4. Publish the complete file using an atomic **no-overwrite hard link** to the
   validated UUID CSV/TXT reference. Existing files and symlinks cause failure;
   this deliberately avoids `os.replace` and overwriting POSIX rename behavior.
5. Commit the database transaction. On success, unlink only the owned staging
   name, leaving the complete final file and committed document/audit rows.
6. On a handled write, publication, flush or commit failure, roll back the database
   and remove the operation's provisional entries only when their filesystem
   identity still matches. A collision or a file replaced by another operator is
   preserved. No directory sweep, wildcard deletion or historical orphan repair
   runs. Errors return generic 503 without storage paths or SQL values.

Concurrent publishers cannot overwrite each other: atomic publication has one
winner for a shared reference, while database uniqueness protects record IDs and
storage references. Production-generated references remain fresh UUIDs. Cleanup
also checks root containment and regular-file identity before unlinking; it does
not follow or remove replacement symlinks. The existing CLI seed process is
unchanged and remains non-destructive; this reliability change targets HTTP
administrator creation, not historical seed/orphan recovery.

The storage filesystem must support local hard links (for example NTFS on Windows
or a normal POSIX local filesystem). Unsupported publication fails closed; there
is no unsafe overwrite fallback. This is compensating cleanup, not a distributed
transaction: abrupt process termination/power loss and cleanup failures caused by
OS permissions/locks can still leave residue. Such failures log a generic review
message. The private directory must remain trusted; this is not protection from
a hostile host administrator or arbitrary concurrent local filesystem tampering.
No schema change, data reset, automatic record edit or historical file deletion
is required.

Focused verification, from PowerShell at the repository root:

```powershell
$reliabilityTemp = Join-Path (Get-Location) ("generated/pytest-reliability-" + [guid]::NewGuid().ToString("N"))
.\.venv\Scripts\python.exe -m pytest -q tests/test_creation_reliability.py tests/test_document_policy.py --basetemp "$reliabilityTemp"
$reliabilityFullTemp = Join-Path (Get-Location) ("generated/pytest-reliability-full-" + [guid]::NewGuid().ToString("N"))
.\.venv\Scripts\python.exe -m pytest -q --basetemp "$reliabilityFullTemp"
node --test tests/test_admin_interactions.cjs tests/test_document_views.cjs tests/test_navigation.cjs
git diff --check
```

Manual verification uses separate administrator and employee browser profiles:

1. Sign in at `http://127.0.0.1:5001/login`. As administrator, inspect notebook.txt's
   current status, sensitivity and classification without saving changes. Note
   its UUID. Read the inventory's employee-policy explanation.
2. As employee, clear all library filters and refresh. For a Confidential or
   Restricted/archived record, verify exclusion and generic 404 at both
   `/employee/documents/<UUID>` and `/employee/documents/<UUID>/download`, including
   with `?role=admin&sensitivity=public`. If the record is already Active Internal,
   it should be listed; do not change it merely to recreate an older observation.
3. If a separate authorized test is desired, create a **new** fictional Active
   Internal normal example and an Active Internal decoy using neutral filenames.
   Both should appear and preview/download identically without hidden labels.
   Create an Active Confidential test decoy and verify exclusion. Keep notebook.txt
   unchanged unless its administrator explicitly intends to change its policy.
4. Verify employee requests to administrator inventory/detail/edit return 403.
   Sign out and verify protected requests redirect to login. Check Document
   Activity for successful create/update records and retained genuine history.
5. Use isolated pytest fault injection for storage/commit failure checks. Do not
   interrupt the live database, remove real files, force collisions in live storage,
   or delete historical orphans as part of manual verification.

## Milestone 10.1: administrator navigation

On the authenticated application (port 5001), **Alert severity** at
`/dashboard/alert-severity` summarizes database alerts by severity and review
state, with links to filtered Security Alerts. **Recent events** at
`/dashboard/recent-events` shows the latest 25 database audit records and links to
full Event History. Alert IDs open an investigation; administrators can mark an
unreviewed alert reviewed using the CSRF-protected form, which records the action.
The administrator Demo Document Library contains fixed sample fixtures. Use
**Document management** (`/dashboard/manage-documents`) for database records.
These pages require an administrator; the separate public preview on port 5000
remains unchanged. Start the existing application with `.\.venv\Scripts\python.exe run.py`
and sign in at http://127.0.0.1:5001/login. No database initialization or seeding
is needed for an existing installation.

## Milestone 11.1: durable detection recovery

For an existing installation, stop the authenticated application and make a
consistent SQLite backup using your normal backup procedure before upgrading.
Confirm `DATABASE_PATH` points to the intended existing database, then run this
**explicit additive migration once** before starting the updated application:

```powershell
.\.venv\Scripts\python.exe -m flask --app app:create_app init-detection-recovery
```

It creates only the `detection_evaluation` table and its index if absent, checks
an existing table for compatibility, and leaves prior rows intact. It does not
initialize users, documents, rules or historical work. An uninitialized database
is rejected; point `DATABASE_PATH` at an existing database. For a new installation,
`init-db` includes the table. Do not use `init-db` or a seed command as a substitute
for this migration on an existing installation. No migration runs at startup.

For newly recorded eligible preview/download outcomes, the audit event and its
pending evaluation commit together. A separate transaction evaluates rules and
atomically commits alerts, evidence and completed status. Failures retain the audit
and a failed or pending work item. The administrator overview displays counts;
no exception details, document content or paths are shown. If the recovery table
is missing or unavailable, eligible document delivery fails closed with 503 because
the audit and work item cannot both be persisted.

Recovery is **manual**, not a background worker or an automatic startup job:

```powershell
.\.venv\Scripts\python.exe -m flask --app app:create_app recover-detection --limit 100
```

The command attempts at most the specified 1–1000 oldest pending/failed events
once per invocation; repeat while pending or failed counts remain. A nonzero exit
means at least one attempt failed or recovery was unavailable. Diagnose the generic
server logs and database health, then retry. If recording failure status itself
fails, the original pending/failed record remains available. Concurrent retries
serialize through SQLite and completed work is skipped. Recovered alerts do not
change or repeat review actions.

Existing audit events predate the work table and are **not automatically
backfilled or represented in its counts**; their prior evaluation state is unknown.
Use the existing explicit `replay-detection --mode current --since ... --until ...` command only
if intentionally re-evaluating a known historical interval. Both retry and replay
use current rule settings, actor roles and document classification; historical rule
versioning is deferred to Milestone 11.2. A process crash rolls back the in-flight
evaluation transaction, leaving committed work pending or failed. This is a local
SQLite queue, with manual operation and no external notification or scheduler.

## Milestone 11.2: historical detection context

Before using this version with an existing database, stop the authenticated app,
take a consistent SQLite backup, and confirm `DATABASE_PATH` identifies the
intended initialized database with the Milestone 11.1 recovery table. Run:

```powershell
.\.venv\Scripts\python.exe -m flask --app app:create_app init-detection-history
```

The command adds `detection_snapshot` and `alert_context` tables if absent. It
checks table shape and foreign keys; it does not alter or backfill existing rows.
No migration runs at startup. A fresh database created with `init-db` includes
both tables. The prior `init-detection-recovery` command remains for 11.1 and does
not install these new tables. Document delivery requiring a snapshot fails closed
if the history tables are unavailable.

Each eligible audit event now commits a decision snapshot with its recovery work:
actor role, document decoy classification/sensitivity/status, and up to the same
100 enabled rules previously evaluated. Rule version is the SHA-256 digest of the
canonical rule ID, name, enabled state, severity, and parameters; it is a content
identifier, not a sequential revision. A retry uses this snapshot even after those
values change. Newly generated alerts have a separate context recording the rule
version, severity, threshold, window, event outcome/time and classification;
the investigation page displays it. Existing alerts have an explicit unavailable
notice rather than fabricated details. Rule identifiers, fixed windows, evidence
selection and alert deduplication keys remain unchanged.

Replay requires an explicit mode and bounded UTC range:

```powershell
.\.venv\Scripts\python.exe -m flask --app app:create_app replay-detection --mode historical --since 2026-11-16T00:00:00Z --until 2026-11-17T00:00:00Z
.\.venv\Scripts\python.exe -m flask --app app:create_app replay-detection --mode current --since 2026-11-16T00:00:00Z --until 2026-11-17T00:00:00Z
```

Historical mode uses recorded snapshots and reports a nonzero result when any
selected event lacks one; it never invents historical inputs. Current mode
intentionally evaluates under current policies, roles and document metadata, and
new alert contexts say `current-policy`. Both modes can create alerts; neither
rewrites existing alerts or review records. Existing deterministic alert IDs mean
an already-existing alert wins, including across policy changes, so current-mode
replay is not a complete what-if simulation. Historical replay uses the current
audit-event evidence set and cannot reconstruct deleted, subsequently inserted,
or otherwise altered historical evidence. SQLite is not a tamper-proof store.

11.1 pending/failed work created before snapshots has unknown historical context.
Normal recovery leaves it failed rather than guessing. After intentional operator
review, the following explicitly opts legacy work into current-policy evaluation;
it does not overwrite available snapshots:

```powershell
.\.venv\Scripts\python.exe -m flask --app app:create_app recover-detection --limit 100 --legacy-current-policy
```

The older Milestone 10 and 11.1 descriptions of replay and recovery policy are
historical; this section supersedes them. Recovery remains manual, bounded and
idempotent, and the original audit history and legacy alert facts remain intact.

## Display time and filters

Authenticated audit and alert pages display timezone-aware timestamps in
Pakistan time using the IANA `Asia/Karachi` zone. The `tzdata` dependency supplies
IANA rules on Windows; historical daylight-saving dates display their actual
abbreviation (such as PKST), while current standard time displays PKT. UTC values
remain in the database and in each time element's `datetime` and title attributes.
The Event History and Document Activity date filters remain **UTC**; their end
minute remains inclusive. Dashboard chart bins remain aligned to UTC clock hours,
with their labels displayed in Pakistan time. The separate public fixture preview
continues to use its explicitly labeled fixed UTC sample times.
