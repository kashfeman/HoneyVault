# HoneyVault architecture

## Scope and status

Employee self-registration adds a separate `employee_registration` table via the
explicit `init-employee-registration` command. Existing account activation flags
remain unchanged. Pending and rejected requests cannot sign in; approval updates
the request and employee account together. Earlier statements about absent public
registration describe historical milestones. See the README for backup and migration.

Milestones 2–5 supply frontend workspaces and an isolated local Flask preview.
Milestone 6 adds the separate application factory and persistent database schema.
Milestone 7 adds authentication, CSRF and role-protected presentation routes.
Milestone 8 adds secure employee document operations. Server-side document
outcome auditing and a bounded administrator Document Activity page are now
implemented. Milestones 9 and 10 add administrator document management, real rule
evaluation, alerts, investigations and database-backed event history/analytics.
Earlier milestone sections record historical boundaries; the Milestone 10 section
below describes its original detection behavior; Milestones 11.1 and 11.2 supersede
its recovery, historical context and migration details. The public port 5000 preview
remains fictional.
Build a small Flask application backed by SQLite for a controlled university
demonstration within 10–14 days. Avoid distributed services, background workers,
and machine-learning infrastructure unless a demonstrated need arises.

## Module boundaries

### Milestone 10 implementation (historical)

`app/detection/engine.py` evaluates genuine employee `document.preview` and
`document.download` outcomes. It reuses the existing DetectionRule/Alert models
and alert_events association; no tables, columns or migrations were added.
`app/detection/views.py` supplies the authenticated overview, Security Alerts,
Event History, investigation, review and rule settings. Registration replaces
only this application's shared fixture views; the public preview blueprint and
its fictional alerts/events remain unchanged. New templates under `security/`
reuse the navy/cyan layout and existing CSS without frontend simulation handlers.

The explicit `init-detection-rules` CLI inserts missing default IDs without
overwriting existing settings. There is no startup setup or destructive migration.
Rules have parameters `{kind, threshold, window_seconds}`, a Low/Medium/High
severity and enabled state. Supported kinds/defaults are decoy (each successful
decoy event, High), repeated_access (same actor/document, 5/300s, Low), denied
(same actor across known documents, 3/300s, Medium), downloads (same actor across
documents, 10/300s, Medium). Thresholds are bounded 1–100, windows 10–86400s;
decoy threshold is one. Unknown/legacy structures and critical severity are
preserved but ignored by this evaluator. At most 100 rules in ID order execute.

Time-window rules use epoch-aligned, fixed UTC intervals `[start,end)` rather
than rolling windows. Only qualifying events at or before the evaluated event's
UTC timestamp contribute. Queries filter actor, action, outcome and document
scope; evidence is deterministically ordered by timestamp/UUID and bounded to
the threshold. Actor must currently have employee role. Denied events must have
a validated document reference. Missing/invalid IDs, missing files, errors,
listings, admin operations and review/configuration actions do not trigger rules.
Decoy classification remains separate from employee sensitivity/status policy.
Rules never authorize access and no detection result is exposed to employees.

Stable UUID5 identifiers encode rule+event for decoys or rule+actor+scope+window
for threshold rules. SQLite `INSERT ON CONFLICT DO NOTHING` handles concurrent
evaluation/retries without overwriting existing alert facts. Alert and evidence
insertions share one transaction. Different rules can legitimately signal the
same event. Threshold alerts freeze the first qualifying evidence sample; later
events do not create another alert within that same rule/scope/window.

`audit.recording.record_outcome` retains its fail-closed audit transaction:
audit failure rolls back and blocks document delivery with safe 503. Once that
genuine event is durable, synchronous evaluation runs in a separate transaction.
Detection database failures roll back alerts and links, retain the audit record,
log a generic replay-required error without SQL parameters, and allow the
authorized response. Thus a crash/failure between commits can leave an event
unevaluated, never a half-linked alert or deleted audit. There is no background
retry or durable evaluated marker. The explicit `replay-detection --since ...
--until ...` CLI processes up to 10000 access events in a chosen UTC range,
chronologically, committing per event; narrowed ranges and safe reruns recover
failures. Replay uses current rule configuration, actor roles and document decoy
flags, not historical snapshots. Startup never silently replays older records.

Admin-only routes are `/dashboard`, `/dashboard/alerts[/<uuid>]`,
`/dashboard/events[/<uuid>]`, GET/POST `/dashboard/detection-rules`, and POST
`/dashboard/alerts/<uuid>/review`. Existing `/dashboard/document-activity` remains
the document-only history. All reads enforce server-side admin authorization;
POSTs retain global CSRF. Lists/evidence use 25 rows/page with page cap 1000;
event details cap related alerts at 100. Filters use bound SQL parameters and
literal wildcard escaping; UTC minute bounds are validated. Templates receive
explicit metadata projections, never storage references, passwords or contents.
Only the existing authorized inventory preview deliberately displays file text.

Review uses a conditional unreviewed→reviewed update. The status update,
administrator-attributed `alert.review` event and its alert_events link commit
together; retries/concurrent repeated reviews do not duplicate history. Review
events have rule/document references and server UTC time. Rule settings updates
record `rule.update` atomically. These actions are not fed back into document
detection. Historical events and alert explanations are never edited/deleted
through this UI. Notes, reopening and rule-kind creation are out of scope.

The authenticated overview uses SQL aggregates for alert totals, severities and
unreviewed counts; real document list/preview/download outcomes populate recent
events and six four-hour chart groups over the latest 24 UTC clock hours through
now. It includes errors/denials as outcomes and does not pair synthetic
request/response fixtures. Legacy critical alerts remain visible/countable,
although this engine only emits Low/Medium/High. Port 5000 remains clearly
labeled fictional. The authenticated Demo document library remains a labeled
read-only presentation example; management uses real inventory.

Tests in `test_detection.py` cover real preview/download signals, thresholds,
time boundaries/scopes, UTC evidence, severities, concurrency/deduplication,
legacy config safety, replay, partial transaction failures, role/CSRF boundaries,
review attribution, filters/pagination, content exclusion and an end-to-end
synthetic creation/access/review scenario. All tests use isolated SQLite/private
storage. README contains exact PowerShell setup, test and manual demo commands.
The local SQLite store is not tamper-proof, current metadata is not a historical
snapshot, fixed windows miss boundary-spanning bursts, and successful response
preparation does not establish human reading, download completion or intent.

### Repository module map

| Location | Planned responsibility |
| --- | --- |
| `app/__init__.py` | Application factory, configuration loading, and module registration |
| `app/auth/` | Login/logout, password verification, session identity, and reusable role checks |
| `app/documents/` | Document metadata, synthetic generation, and authorized preview/download |
| `app/audit/` | Consistent event recording for requests, outcomes, and denials |
| `app/detection/` | Deterministic event correlation, severity assignment, and explained alerts |
| `app/detection/views.py` | Real administrator alerts, investigations, rule settings, event history and metrics |
| `app/templates/` | Shared layouts and future server-rendered pages |
| `app/static/` | Public CSS, JavaScript, and image assets only |
| `tests/` | Authorization, document access, audit, rule, and demo scenario tests |
| `scripts/` | Isolated public frontend preview and synthetic presentation fixtures |
| `docs/` | Architecture, security assumptions, evaluation, and developer guidance |

Use Flask blueprints for feature routes when implemented. Keep security checks
and business rules out of templates. Add shared configuration or persistence
modules under `app/` only when needed; do not create empty abstractions now.

## Planned request and detection flow

1. Resolve the authenticated account and validate the requested action.
2. Enforce role and document access policy on the server for every request,
   including direct preview/download requests and administrator endpoints.
3. Record the request and its outcome, including denied or failed access.
4. Evaluate relevant audit events using deterministic rules.
5. Expose events and explained alerts to authorized administrators.

Audit records should carry an event identifier, timezone-aware UTC timestamp,
actor reference (or anonymous status), action, document reference where known,
outcome, and reason. Correlate request/outcome records so repeated-activity rules
count attempts consistently. Avoid logging passwords, session tokens, secrets,
or document contents.

Detection should use stable document identifiers and explicit decoy metadata,
action, and repeated activity within a defined time window. Each alert should
retain its rule identifier, severity, explanation, and supporting event
references. Define thresholds, severity ordering, and duplicate-alert behavior
alongside scenario tests before implementing rules; identical inputs should
produce identical decisions. Benign documents provide comparison scenarios.

## Security assumptions and storage

- Operate only in an authorized, controlled demo with synthetic accounts and data.
  Alerts demonstrate suspicious behavior; they do not establish malicious intent.
- Use password hashing, secure session configuration, CSRF protection for state
  changes, input validation, and escaped output when those features are added.
- Enforce access on the server; hidden links and client-side role checks are
  insufficient. Apply explicit policies to admins and employees.
- Resolve documents through server-controlled metadata and a private storage
  root. Reject traversal and arbitrary filesystem paths. Never put decoys or
  benign protected files under `app/static/`.
- Preview CSV/TXT as escaped text with bounded content; serve downloads with
  controlled response headers. Do not execute document content.
- Store SQLite and private documents under ignored `instance/`; generated demo
  artifacts belong under ignored `generated/`. Store local secrets in ignored
  `.env`. The tracked `.env.example` contains placeholders only.
- SQLite audit records are suitable for a local demonstration, not tamper-proof
  evidence against a database or host administrator. External monitoring,
  hidden tracking, macros, spyware, and real confidential data are out of scope.

## Development and evaluation

Add dependencies only with implemented features. Future setup should validate
required configuration and reject placeholder secrets before enabling login.
Use temporary databases and isolated storage for automated tests. Test direct
URL access, role denials, traversal attempts, safe previews, UTC audit outcomes,
rule boundaries, repeated attempts, and benign comparison activity.

Explicit setup adds missing synthetic fixtures or default rules without resetting
existing data. Do not reset the development database or its storage. Keep runtime artifacts out of source
control, and keep unrelated files and Git history intact.

## Decisions to review before implementation

- The account/role and document access matrix, including employee visibility.
- Event fields, request correlation, and audit-write failure behavior.
- Rule thresholds, time windows, severity levels, and alert deduplication.
- Demo reset scope and safeguards against resetting unintended data.

## Milestone 2 preview boundary

`scripts/preview_frontend.py` owns a separate preview factory with GET routes
for `/`, `/login`, and `/dashboard`. The runner binds to `127.0.0.1:5000` with
debugging disabled. Production feature packages remain reserved for later integration;
`app/__init__.py` now owns the separate Milestone 6 backend factory.

Shared templates live under `app/templates/layouts` and `components`; feature
templates live under `auth` and `dashboard`. Local CSS supplies design tokens,
responsive layouts and focus indicators. Vanilla JavaScript enhances the mobile
menu and optional password visibility. Navigation remains visible without
JavaScript. Login inputs have no names and are never submitted.

The dashboard receives fixed fictional event fixtures from the preview runner.
Metrics, chart values, dates and severities are static illustrations. There are
no sessions, database operations, downloads, role checks, audit writes, detection
rules or background requests. Page access signifies no authorization. Future
backend routes must implement security before connecting real view models.
Preview smoke tests are rendering checks, not security tests.

Exact setup, preview, test commands and manual browser checks are in README.md.

## Employee and document presentation extension

The same isolated preview runner now serves `/employee`, `/employee/documents`,
and `/employee/documents/<document_id>`, plus corresponding document routes under
`/dashboard/documents`. Employee templates use their own layout and navigation;
administrator document pages reuse the existing administrator shell. Neither
layout enforces a role. Existing login and overview routes retain their behavior.

`scripts/frontend_data.py` owns all public document presentation records. The
records intentionally have no decoy classification, sensitivity or policy fields.
No such metadata is serialized into employee HTML, attributes, JSON or scripts.
The examples are fictional guides, schedules, budgets and planning text; they
are not private files. A future security inventory must remain separate from
employee-facing view models and enforce access through production blueprints.

GET search/category/sort parameters filter these in-memory fixtures only.
Templates render cards, a table alternative and escaped CSV/TXT preview text.
The small local `documents.js` toggles views without persistence or network calls.
No loading simulation is needed for synchronous rendering. Downloads remain
disabled and explicitly pending backend integration. No monitoring or audit
events are produced. Unknown document IDs return a recoverable 404, not an access
decision. New focused tests cover rendering, filter behavior, escaping, missing
references, classification-free responses and the view switch.

## Milestone 4 administrator presentation

`scripts/admin_preview.py` adds a read-only preview Blueprint under `/dashboard`
for `manage-documents`, `alerts` and `events`, including record-detail routes.
Existing preview routes and production package markers are preserved. This
Blueprint is a public UI demonstration, not an administrator authorization layer.

`scripts/admin_demo_data.py` is the authoritative administrator fixture source.
It enriches copies of public document records with filename, classification,
sensitivity, creation date and status. Public fixtures remain unchanged; employee
templates are never passed enriched records. Administrator assets are scoped to
the administrator layout. This avoids metadata leaks through employee markup,
attributes, scripts or embedded JSON without pretending to enforce server access.

Alert and event fixtures reference stable document IDs. Each authored alert links
to supporting events; linked events point back to the same alert and rule. Each
request/response pair shares a correlation ID. UTC timestamps are deterministic.
The overview derives counts and chart bins from this same source; request and
response events are counted separately, not as unique document interactions.
There is no rule engine or audit writer. Denials are illustrative content only.

Presentation filters select in-memory records using GET parameters. UTC date/time
bounds are validated and inclusive to minute precision; invalid ranges produce
visible errors. Inventory cards replace its wide table on smaller screens; event
and alert tables retain semantic headers and labeled horizontal scroll regions.
Detail pages include chronological supporting-event timelines and recovery links.

Native dialogs demonstrate required fields, validation, cancellation and a text
confirmation without file generation or record changes. Review toggles affect only
the current DOM and reset on reload/navigation. Snapshot filters are unaffected
by temporary review changes. No browser/server persistence is used. Audit history
has no edit/delete controls. Future production work must separately implement
authentication, roles, CSRF controls, storage, secure file handling, rule evaluation
and audit integrity before connecting these views to backend services.

## Milestone 5 presentation quality

Recent dashboard events sort by timestamp, independent of fixture tuple order.
The existing shared snapshot still drives document/event/alert counts. Public
records remain free of administrator classifications and sensitivity fields.

The app-level 404 handler selects the current workspace layout and a safe home
link, without showing the requested path or internal exception details. It does
not change existing record-specific recovery routes or imply authorization.
The stale-process/occupied-port guard and local-only startup behavior are retained.

Mobile disclosure navigation manages keyboard focus; dialogs explicitly wrap
Tab/Shift+Tab and use native modal/cancel behavior. Temporary review state resets
on persisted `pageshow` as well as normal reloads. All state remains in the current
DOM; there are no browser storage or backend writes. Audit records stay read-only.

Optional `tests/browser_frontend.cjs` drives an installed headless Edge via its
loopback debugging interface using Node's built-in WebSocket/fetch APIs. It checks
responsive layout and actual native-browser interactions without third-party
packages. Temporary profiles are isolated and removed, and optional small
screenshots stay under ignored `generated/`. Unit tests remain lightweight;
assistive-technology and cross-engine validation remain manual.


## Milestone 6 implemented persistence

`create_app()` initializes the shared Flask-SQLAlchemy extension without creating
tables or seeding records. Development configuration reads `SECRET_KEY` and
`DATABASE_PATH` from the process environment; testing configuration can use
in-memory SQLite or an explicit temporary URI. Milestone 6 originally exposed JSON `/health` and CLI `init-db`. Milestone 7
adds authentication, public static styling assets and protected presentation routes.
The separate public preview remains on port 5000; `run.py` serves the backend on
127.0.0.1:5001 with debug/reload disabled. Health is process liveness only.

| Table | Fields and constraints |
| --- | --- |
| `user` | Integer PK; unique required username; required password_hash; role constrained to admin/employee (default employee); required active flag; created_at/updated_at UTC timestamps |
| `document` | UUID string PK; required filename, category, format and unique storage_reference; is_decoy flag; sensitivity constrained to public/internal/confidential/restricted; status active/archived |
| `detection_rule` | Stable string identifier PK; required name, JSON parameters, severity low/medium/high/critical and enabled flag |
| `audit_event` | UUID string PK; required occurred_at UTC timestamp, action and outcome; nullable actor_id, document_id and triggered rule_id FKs |
| `alert` | UUID string PK; required severity, rule_id FK, explanation, created_at UTC and review_state unreviewed/reviewed; nullable actor_id and document_id FKs |
| `alert_events` | Composite PK (alert_id, event_id), both required FKs; connects alerts with supporting audit events |

Users, documents and rules each have one-to-many relationships with audit events
and alerts. Alerts and audit events have a many-to-many supporting relationship.
Nullable event actors allow future anonymous attempts; nullable documents/rules
allow events without those references. Alerts require a rule but can describe
activity without a known actor/document. Reverse ORM relationships are available.
Foreign keys reject nonexistent references; no automatic delete cascades are
configured. Deletion and retention policies are future service-layer work.
No public API serializes any of these models.

Indexes cover event timestamps, alert creation/review state, all actor/document/
rule foreign keys, document category/status, and reverse supporting-event lookup.
PKs and unique fields receive SQLite's uniqueness indexes. ORM inserts supply
UUIDs and UTC defaults; user updated_at changes on ORM updates. These timestamps
are application-maintained, not database triggers or tamper-proof evidence.
`UTCDateTime` rejects naive timestamps, normalizes aware inputs to UTC for SQLite
storage, and restores timezone information on retrieval.

Werkzeug hashes passwords with its default salted scrypt algorithm through
`User.set_password`; `check_password` verifies hashes. Milestone 7 reuses these helpers for credential verification and CLI account creation. JSON parameters are stored only;
no evaluation or parameter validation engine exists. Reassign parameter dictionaries
to persist edits rather than mutating nested JSON in place.
`storage_reference` is private metadata, not a trusted filesystem path: future
file services must enforce the private root and reject traversal before use.

SQLite foreign-key enforcement is enabled for each SQLAlchemy SQLite connection
using a fixed PRAGMA. All record operations use SQLAlchemy. The default database
is under ignored `instance/`. `init-db` creates missing tables non-destructively,
is repeatable, and creates no users or business data. It is not a schema migration
system. No destructive reset command is provided. The existing `.gitignore`
already excludes local secrets, SQLite files and instance storage.

Milestone 7 supplies session authentication, CSRF and explicit employee/admin
policies for presentation routes. Future document services must add record-level
access policy before passing private records into shared templates. Public preview fixtures must remain
separate from real inventory, audit events and classifications.


## Milestone 7 authentication and account access

`app/auth/` initializes Flask-Login, Flask-WTF CSRFProtect and Flask-Limiter.
`UserMixin` adds the Flask-Login interface to the existing User model without
changing its database columns. `login_required` is provided by Flask-Login;
`role_required` wraps it and enforces exact database role equality. Inactive or
missing users fail session loading. Admins are intentionally denied employee
routes and employees are denied all administrator routes. Client parameters never
select the authenticated role or account.

The additional `auth_session` table has a 64-character SHA-256 token digest PK,
required indexed user_id FK and required indexed UTC expires_at. The random
32-byte session token is carried inside Flask's signed cookie; only the digest
is stored server-side. Login clears pre-authentication state, rotates CSRF state,
and establishes a new database-backed authentication record. Logout is POST-only,
validates CSRF, deletes the record, and clears browser state. This makes signed
cookie replay ineffective after logout. Records expire after an absolute
30-minute lifetime and are checked on every authenticated request. Opportunistic
cleanup removes expired records on successful login. No remember-me is enabled.
Concurrent browser sessions are allowed; logout revokes the current session only.

A private signing key of at least 32 characters is required for auth/workspace
requests; missing or short keys yield 503. CLI init/account creation and health
remain usable without a key. The key is never generated at application startup.
Development HTTP requires explicit HONEYVAULT_ENV=development; other values use
Secure cookies. HttpOnly, SameSite=Lax, no-store pages, frame denial, no-referrer
and nosniff headers supplement server-side checks. HSTS is sent for HTTPS requests.
The application does not automatically trust forwarded headers.

Login uses generic errors and a random dummy hash for unknown accounts. POST
attempts are limited per source IP to 10/minute and 50/hour using process-local
memory, which is a documented local-demo limitation. No persistent failed-login
or audit records are produced. Request bodies and password length are bounded.
Flask-WTF protects state-changing routes globally. Fixed role landing pages ignore
all next parameters, avoiding redirect parsing ambiguities and URL data leakage.

`create-user` is local CLI only, permits explicit employee/admin roles, prompts for
a hidden confirmed password, hashes it and rejects duplicates. No public account
registration, credential provisioning seed, account recovery, password-change UI,
MFA or persistent lockout is implemented. CLI creation requires prior init-db.

`app/workspaces.py` reuses sanitized public document fixtures and the existing
administrator preview blueprint. It wraps each administrator view in this app's
view registry without mutating the shared blueprint or public preview factory.
The frontend preview still runs independently on port 5000 with no authentication
or database requirement. Conditional template mode retains the preview markup
and disclosures while the real app supplies login, logout and accurate notices.
Employee views never receive administrator fixtures, classification or sensitivity.
No real document content, alert processing or administrator write operations are
connected. Existing browser-only simulations remain demonstrations.

Tests cover real CSRF, session replay after logout, expiry, inactive users,
password failure, fixed redirects, source-IP throttling, CLI account safety,
role changes and every administrator route group, plus prior database/frontend
contracts. Windows-compatible temporary databases live under ignored generated/
pytest-<UUID>; every run has its own directory and preserves prior run artifacts. See README for
exact local setup and test commands.


Implementation references: [Flask-Login](https://flask-login.readthedocs.io/en/latest/),
[Flask-WTF CSRF](https://flask-wtf.readthedocs.io/en/1.2.x/csrf/) and
[Flask-Limiter](https://flask-limiter.readthedocs.io/en/stable/).

## Milestone 8 employee document service

The port 5001 employee routes now use `app/documents/service.py` and SQLAlchemy
`Document` rows rather than `scripts/frontend_data.py`. Port 5000 and administrator
presentation routes retain those fixtures. No database columns/tables changed.

Request flow: Milestone 7 session/active account check -> exact employee role ->
shared document eligibility query -> UUID lookup -> bounded private file read ->
allowlisted presentation dictionary or attachment bytes. Employee home and library
use the same eligibility query for records, categories and counts. Search uses
bound SQLAlchemy expressions with escaped LIKE metacharacters. Sort expressions
come from a fixed allowlist with filename and ID tie breakers. No timestamp sort
is fabricated from the timestamp-free model.

Eligibility requires active status, public/internal sensitivity and CSV/TXT format.
All eligible employees share access; no per-user/team grant table exists. Decoy
status is irrelevant to permission checks. The ORM object is retained only inside
the service/route; templates receive ID, filename as title, category, format, and
escaped content for preview. No classification, paths, rules or administrator
metadata are serialized. Ineligible/missing/invalid records have generic 404s.

`instance/documents` is the default private storage root, configurable through
`DOCUMENT_STORAGE_ROOT`. It cannot overlap static storage. Only flat ASCII
storage filenames ending in the record's CSV/TXT format are accepted; document
filenames must also have matching extensions. Absolute paths, traversal, Windows
separators/drive paths/alternate streams, symlink files, nonregular files, invalid
UTF-8, NULs and files over `DOCUMENT_MAX_BYTES` (default 1 MiB) are rejected. Reads
are bounded even if a file grows. Operators must keep the root and database
trusted and private: checks are not an atomic defense against concurrent hostile
local filesystem modification, hard links or a compromised host.

Preview content is ordinary escaped Jinja text inside `pre`. Download reads the
same validated bytes and uses an in-memory attachment with a Werkzeug sanitized
filename, explicit text type, no conditional validators and no-store/nosniff.
There is no raw-path HTTP endpoint or document file beneath static. Existing
application-wide response headers and revocable authentication remain in force.

`app/documents/demo.py` registers the explicit `seed-demo-documents` CLI. Four
fictional fixtures (two decoys) use stable UUIDv5 identifiers and exclusive file
creation. Existing rows/references/files are skipped, not replaced or reset.
The command requires initialized tables and a trusted local operator. A database
failure after file creation can leave an orphan; subsequent seeds preserve that
file rather than overwrite it. There is no file repair or administration workflow.

Milestone 8 originally reserved audit integration at the lookup/policy/read boundary.
The current repository includes the later recorder documented in the next section;
employee-library reviews preserve that existing functionality. It stores actor,
validated document, action, outcome and UTC context, including attributable denials,
without file contents, private paths, search text, credentials or session tokens.
Detection may later join events with private decoy metadata server-side; rules
and alert generation remain unimplemented.
Tests in `tests/test_documents.py` cover these contracts using temporary SQLite
and private storage, alongside the existing authentication and frontend suites.
Exact setup and verification commands are in the Milestone 8 README section;
older milestone sections describe their historical implementation boundaries.

## Implemented document activity auditing

This section supersedes historical milestone notes that audit capture is pending.
The existing `AuditEvent` schema is reused unchanged: UUID ID, aware server UTC
`occurred_at`, authenticated actor FK, nullable validated document FK, action and
outcome. `rule_id` remains null. No table, migration, seed/reset or duplicate audit
model is introduced; existing users, documents, events and alert records remain.

`app/audit/recording.py` supplies a decorator applied outside `role_required` to
the real employee home/library/preview/download routes. The public preview factory
and administrator fixture routes do not use this decorator. Home/library requests
record `document.list`; previews and downloads record `document.preview` and
`document.download`. Role denial is captured for authenticated active users as
well as record-policy denial. Client identity, event type, timestamps and other
request metadata are never trusted for event creation. Each matched GET/HEAD
operation has one outcome, not a fabricated request/response pair.

After preparing the response, the decorator commits the event before releasing
it. A role/document HTTP exception is recorded before being reraised through the
existing safe error handler. Unexpected errors roll back the failed transaction,
record an `error` outcome where possible and retain Flask's normal error handling.
Audit SQLAlchemy failure rolls back, emits only a generic log message, closes any
prepared response and returns generic 503; successful unaudited file delivery is
blocked. Failure at authentication/session loading is outside this recorder.

Outcome semantics:
- `success`: an authorized response was prepared, including list and HEAD reads;
  this does not prove human access or completed network delivery.
- `denied`: authenticated wrong-role 403 or a known, ineligible document's 404.
- `unavailable`: invalid/missing UUID or a known eligible document with a missing,
  unsafe, oversized, unsupported or unreadable file; HTTP remains generic 404.
- `error`: another response/error condition such as an unexpected server failure.

Only canonical UUIDs that resolve to actual rows are stored as document FKs.
Unknown/malformed references and collection access use null. No raw requested IDs,
paths, query strings, file bodies, passwords, tokens, exception details, decoy flags
or sensitivity fields are persisted by the recorder. Anonymous/inactive/expired
requests and unknown route patterns have no event in this authenticated scope.

`app/audit/views.py` registers `GET /dashboard/document-activity` on the backend
only. The exact admin role and active/revocable session policy is mandatory.
Employees cannot read anyone's audit history, even with actor/role query arguments.
The query projects only event ID/time, actor ID/current username, document UUID/
current filename, action and outcome. It selects only the recorder's document
namespace with null rule reference. Legacy/unrelated events and public fixtures
are not recast as real document activity. There is no synthetic fallback.

Search uses bound SQLAlchemy expressions and escaped LIKE metacharacters across
public reference/name/action fields. Action/outcome use allowlists; actor IDs,
canonical document UUIDs, page numbers and UTC date controls are validated. Start
and end minute bounds are inclusive. Descending occurred_at plus descending ID
provides deterministic ordering for ties. Each page fetches at most 26 rows and
renders at most 25; offsets are capped by page 1000. No unbounded actor/document
choice lists or full-table count is loaded for the page. Existing time/actor/
document indexes are reused; substring searches can still scan SQLite rows.

The existing administrator layout/sidebar links to this view only in authenticated
mode. Shared notices and employee preview copy now disclose document auditing.
Security Alerts, Alert Severity, Recent Events, Event History and the overview
chart still use authored, explicitly labeled fixtures, with links distinguishing
the recorded activity table. There is no rule evaluation, live monitoring stream,
alert generation or investigation implementation. Port 5000 remains public,
fixture-only and database-independent. Authentication and response headers remain
unchanged apart from a generic 400 for invalid filters and generic 503 wording.

SQLite is local demonstration persistence, not append-only/tamper-proof evidence.
There is no retention/deletion job, signed log, immutable name snapshot, retry
queue, external clock verification or export endpoint. Audit failures can block
document access. Rows arriving during navigation may shift offset pages. Future
rules may consume the recorded actions and server-only document metadata; no
rules, alerts, correlations or investigations are added by this change.

`tests/test_audit.py` exercises real request outcomes, attribution spoofing,
permission/missing-file behavior, commit failures and rollback, errors, reload
persistence, ordering/ties, filter validation, search/pagination bounds, role
boundaries and secret/content exclusion. Existing document/auth/frontend tests
remain active. `tests/conftest.py` supplies a fresh UUID-named writable temporary
directory under `generated/` unless `--basetemp` is explicitly supplied; existing
test artifacts are not deleted. Exact startup, unique-directory test commands and
manual two-session browser verification are in README's auditing section.

## Milestone 9 administrator document/decoy management

`app/documents/management.py` connects the existing backend inventory/detail
endpoint names to real `Document` records and adds GET/POST creation and edit
forms. `register_management` replaces only the authenticated application's view
registry after the shared preview blueprint is registered. The public port 5000
factory is not mutated and retains fixture simulations. The real forms do not use
the simulation JavaScript or require JavaScript for submission. Existing admin
layouts, filters, tables/cards and styling are reused.

The module reuses `role_required('admin')`, global CSRF and existing private
storage/read validation. Inventory queries are bounded to 26 fetched/25 rendered
rows per page, page 1–1000, with allowlisted filters and escaped literal searches.
Administrator presentation dictionaries omit storage references. The unchanged
model has no creation date, so the UI explicitly says it is not recorded.

New CSV/TXT content comes only from fixed server-authored synthetic templates;
normal and decoy generation share the same bytes for each format. Form input is
limited to safe display filenames, known categories, supported format, normal/
decoy classification, schema-supported sensitivity/status and synthetic-use
confirmation. Unknown/protected/duplicate fields and file uploads are rejected.
The server generates a fresh UUID for both record ID and flat storage reference,
checks the existing byte limit and private-root separation, stages complete bytes
and atomically publishes without overwriting an existing entry. Supplied paths
cannot select a storage location. New forms default to archived status.

Edits preserve record ID, file format, bytes and storage reference. Changes to
filename/category/classification/sensitivity/status are validated, and a digest of
the current metadata is checked against the submitted version. A conditional SQL
update matching the original metadata also prevents overwriting concurrent
changes; stale submissions return 409. No delete or file-replacement operation
exists, preserving all historical foreign-key references. Metadata can be managed
when the file is missing/unsafe; the detail page shows a generic unavailable
preview rather than an exception or private path.

`document.create` and `document.update` success events are inserted into the
existing `AuditEvent` table with the trusted administrator ID and server UTC time
in the same database transaction as the document change. Failure rolls back both
and returns generic 503; logs omit exception/SQL parameters. Existing audit rows
and employee recording behavior are preserved. The existing Document Activity
view's action allowlist now includes these real operations; no synthetic records
are inserted into that view. Administrator metadata reads and failed management
writes are outside this new write-event scope. Creation now compensates handled
failures by removing only its own staging and provisional file entries, checked
against their filesystem identities. Historical files are not swept or reused.
Files and SQLite still do not form one crash-atomic transaction; see below.

Employee DTOs and access policy are unchanged: only active CSV/TXT public/internal
records are available, without classification, sensitivity or storage metadata.
Decoy status neither changes that policy nor adds content markers. Administrators
must choose fictional filenames without real information or classification hints.
There is no free-form authoring or upload path that could introduce external data.

Navigation uses dedicated database-backed Alert Severity, Recent Events and Document Activity pages. The authenticated fixture library is clearly separate from the database inventory. Security alerts, event history, rule configuration and investigations use recorded application data; the separate public preview retains its fixtures.

No schema/migration/reset is required. Existing records/files/accounts/history
remain intact. Tests in `tests/test_management.py` cover real creation/edits,
archive/reactivate, permissions/CSRF, input/file/mass-assignment restrictions,
metadata confidentiality, UUID preservation, stale forms, transaction rollback,
bounded queries, navigation and public preview isolation. See README's Milestone 9
section for exact commands, manual browser checks and documented limitations.

## Milestone 9 reliability and access-policy verification

No authorization change is made: the existing employee query requires active
CSV/TXT records with public/internal sensitivity. The separate `is_decoy` flag
never participates in eligibility. Library results, counts, categories, direct
preview and download all retain this policy; query parameters cannot elevate a
record or identity. Active confidential/restricted decoys and all archived
records are denied. Administrator inventory has an administrator-only policy
explanation, without adding security metadata to employee view models.

`service.staged_document()` implements operation-scoped file ownership. It creates
a unique temporary file in the resolved private root, records its filesystem
identity, writes/flushes/fsyncs the complete content, and closes the handle before
yielding a publication callback. Management adds Document and AuditEvent rows,
flushes them, calls that callback and commits within the context. The callback
uses atomic no-clobber `os.link`, keeping the staging name as an ownership anchor
until commit. It never uses overwriting replace/rename. Same-reference concurrent
publishers have one winner; database constraints independently protect IDs and
storage references. A hard-link-capable local filesystem is required (NTFS works).

On normal success the staging name is removed. On handled failure the provisional
published name, if created by this operation, and the staging name are removed
only after regular-file identity and root checks. The database is rolled back.
Cleanup does not enumerate storage, follow replacement links, delete collisions,
remove historical orphans or touch files from another operation. Replaced files
are conservatively retained. Cleanup errors are logged generically without paths
and do not mask the primary failure or falsely undo a successful commit. Existing
seed behavior is unchanged. There is no automatic historical-file cleanup route.

SQLite and file storage are still separate resources. Abrupt termination, power
loss, ambiguous commit acknowledgement, or OS errors preventing cleanup cannot be
made crash-atomic by this protocol; manual review can be needed. There is no
unsafe publication fallback on unsupported filesystems and no protection from a
host administrator racing or altering the trusted private root. No existing data,
account, audit history, notebook metadata or schema is changed by verification.

`tests/test_document_policy.py` covers normal/decoy Internal visibility, Public
visibility, Confidential/Restricted/archived exclusion, inactive accounts,
query/ID bypass attempts, direct preview/download checks and private-metadata
exclusion. `tests/test_creation_reliability.py` covers partial writes, fsync,
publication/flush/commit faults, actual file and database collisions, complete
atomic publication, concurrent publishers, replacement-file preservation and
historical-file retention. Existing authentication, CSRF, document, management,
audit and public-preview suites remain in place. README includes precise manual
steps using separate administrator/employee sessions and isolated fault tests.

## Milestone 10.1 navigation integration

The authenticated administrator severity route aggregates Alert rows by severity
and review state and links to filtered alerts. The recent-events route queries the
latest 25 AuditEvent rows with current actor and document names and links to the
full paginated history. Both use the existing administrator guard and security
workspace database error handling. Alert investigation and CSRF-protected review
continue to use the existing transactional review audit trail. The administrator
fixture library and database-backed management inventory explicitly link to each
other and identify their different data sources. The public preview remains separate.

### Milestone 11.1 detection recovery (supersedes Milestone 10 recovery notes)

`DetectionEvaluation` is an additive SQLite table keyed by audit event ID with
pending, failed and completed states, an attempt count and UTC update time. The
audit event and initial work item commit atomically. A conditional SQLite write
serializes competing evaluations; evaluation, alert/evidence insertion and the
completed transition commit together. A crash or failed commit rolls that
transaction back, leaving the original work item retryable. Failure marking uses
a separate best-effort transaction with generic diagnostics; if it also fails,
the previously durable pending/failed state remains. No exception content is stored.
The administrator overview displays aggregate status; it is protected by the
existing administrator guard. No background worker runs.

`init-detection-recovery` adds the table only to an initialized SQLite database;
`recover-detection --limit` explicitly attempts a bounded batch. The original
range-based replay remains available for intentionally re-evaluating historical
records, which are not backfilled because their prior evaluation state is unknown.
Replay and retry use current rule and document metadata; rule versioning is not
part of this milestone. README specifies migration, recovery and limitations.

### Milestone 11.2 historical decision inputs

For newly tracked events, `DetectionSnapshot` stores bounded rule configuration,
a content-addressed SHA-256 version per rule, actor role, and document state in
the audit/work-item transaction. This is the event-time policy selected for both
initial processing and recovery. `AlertContext` is written atomically with each
new alert and evidence, preserving the applied rule version, threshold, interval,
severity, actor role, document classification, action/outcome and UTC window.
Historical records missing snapshots are unknown; no backfill fabricates them.

`init-detection-history` is an explicit additive migration; `init-db` creates the
new tables only for newly initialized installations. Replay requires `--mode
historical` or `--mode current`; current mode records its source as current policy.
Normal recovery refuses legacy pending work with no context; the explicit
`--legacy-current-policy` option evaluates only such work with current values.
Existing alert IDs and evidence selection are unchanged, so policy changes within
an existing deduplication window do not produce a second alert solely for a new
version. Snapshots do not make SQLite tamper-proof or recreate removed historical
audit evidence. This section supersedes previous replay/recovery descriptions.

Authenticated audit and alert templates format aware stored UTC timestamps with
`Asia/Karachi` for display only. `tzdata` supplies the IANA database where the OS
does not, including Windows; semantic time attributes retain the original UTC
instant. UTC filters, ordering, aggregation windows, event records and detection
behavior are unchanged. Historical Pakistan daylight-saving abbreviations and
offsets follow IANA rules. The public fixture preview retains its fixed UTC labels.
