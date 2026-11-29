# Milestone 12 QA report

## Registration follow-up

The isolated full suite passed **270 tests and 35 subtests** after the employee
registration and approval changes. The JavaScript regression suites passed **5**
tests. Focused registration tests passed **5** tests, including the additive,
repeatable migration and rollback after an injected database failure. Authenticated
browser testing was not available. The live development database was not migrated.
Before demonstrating registration, follow the backup and explicit migration steps
in the README. Account-decision audit records identify the administrator and action,
but the existing schema does not identify the target employee.

Review of `feature/final-integration`, based on main commit `6a0b53b`. Testing
used temporary SQLite databases, temporary private storage and fictional accounts;
the existing development database and private files were not reset or migrated.

## Scope and evidence

Code and regression coverage were reviewed for authentication, role boundaries,
sessions, CSRF, document lifecycle and employee access, audit recording, rule
evaluation, alert review, recovery and historical context. Tests also cover
navigation, dashboard activity buckets, severity and event pages, UTC filtering,
Pakistan-time conversion and selected keyboard interactions. The delivery workflow
test exercises creation, preview, a recorded event and alert, investigation, review,
history, dashboard counts and employee denial using Flask's test client.

Automated tests do not establish visual quality or accessibility in every browser.
No authenticated browser test was completed in this environment: Playwright and
Selenium were unavailable and no browser automation tool was provided. Follow the
manual checks in [the demo script](DEMO_SCRIPT.md) and
[delivery checklist](DELIVERY_CHECKLIST.md), using port 5001. The public preview
on port 5000 is fictional and was not used for this review.

## Results

- Python: full isolated suite passed: 257 tests and 35 subtests in 214.72 seconds.
- JavaScript: 5 passed, 0 failed (`node --test` for the three existing suites).
- New delivery workflow test: 1 passed using isolated storage.
- Ruff security rules on `app`: passed. Running the same rules against the new
  pytest file reported 15 S101 warnings for its normal `assert` statements; a
  rerun ignoring S101 passed.
- `pip check`: no broken requirements. This is not a vulnerability-database scan.
- `git diff --check`: passed on the tracked changes after the documentation edits.

## Findings and limitations

No confirmed application defect was identified that justified a code change. The
new integration test strengthens coverage; it does not claim a browser run.
Detection has fixed UTC windows, no external alert notification and no background
recovery worker. Recovery is an explicit bounded operator command. Snapshots cannot
recreate context that was never captured, and current-policy replay can reach a
different decision. Rate limiting is process-local, and database and private-file
storage require protected backups. This is a local educational demonstration, not
a production-ready deployment or proof of malicious intent.

Before delivery, complete authenticated desktop/mobile and keyboard checks, review
the configured environment and backups, and consider an independent dependency
vulnerability scan. Refer to the README for setup and explicit migration guidance;
do not run migrations on the existing database as part of this review.
