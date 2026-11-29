# Delivery checklist

Complete unchecked items in the intended presentation environment.

## Setup and data

- [ ] Review the README delivery guide and use the authenticated application on port 5001.
- [ ] Confirm the configured database, private storage and signing key belong to the intended installation.
- [ ] Back up the existing database and private files; do not reset, seed or migrate them for the demo.
- [ ] Confirm administrator and employee accounts and an enabled decoy-access rule are available.
- [ ] If using self-registration on an existing installation, back up first and
  complete the explicit registration migration described in the README.
- [ ] Prepare fictional document names and separate administrator and employee browser sessions.

## Security and functionality

- [ ] Verify login, logout, session expiry, role restrictions and CSRF-protected forms.
- [ ] Register a fictional employee, verify pending sign-in is denied, and approve
  the request as an administrator before testing employee access.
- [ ] Verify creation, editing, archive/reactivation, employee preview and download using synthetic content.
- [ ] Verify audit events, alert generation, investigation and review, history and dashboard counts.
- [ ] Check recovery status and review the documented manual recovery limitations.
- [ ] Inspect desktop/mobile layout, empty and populated charts, tables, navigation, focus and Pakistan-time labels.

## Tests and demonstration

- [ ] Run the isolated Python and JavaScript suites and review the results.
- [ ] Run available security and dependency checks; record any limitations.
- [ ] Rehearse [the demonstration](DEMO_SCRIPT.md) and review [the QA report](FINAL_QA_REPORT.md).
- [ ] Confirm the audience understands that alerts are signals, not proof of intent.

## Final Git review

- [ ] Review `git status` and `git diff --check`, then inspect all intended changes.
- [ ] Confirm no database, credentials, secrets, private documents or generated artifacts are staged.
- [ ] Commit only after the owner approves the final changes.
