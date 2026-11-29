# HoneyVault demonstration (5–8 minutes)

Use `http://127.0.0.1:5001`, an existing administrator account and an employee
account, in separate browser sessions. Check that an enabled decoy-access rule is
configured before presenting. Use only fictional document names and content. This
walkthrough creates real audit records and an alert; reviewing it is persistent.
Do not use the separate public fixture preview on port 5000.

Beforehand, complete the explicit registration migration in the README and create
an active internal synthetic decoy. Confirm that the decoy rule is enabled. A fresh
successful preview generates an event-specific alert under that rule; retries or
replay of the same event are deduplicated. If the rule is disabled or evaluation
fails, do not claim an alert was created; check recovery status instead.

1. **Registration (1–2 minutes).** Show the login page, select Create Employee
   Account and register a fictional employee. Show the pending-approval message and
   the generic failed sign-in before approval.
2. **Approval (1 minute).** Sign in as administrator in a separate session. Open
   Employee accounts and approve the pending request. Explain that decisions are
   administrator-only and that the audit record identifies the acting administrator.
3. **Employee access (1 minute).** Sign in as the new employee, show the restricted
   employee library, and preview the prepared synthetic decoy. Explain that active
   public/internal documents are accessible without exposing decoy classification.
4. **Investigate (1–2 minutes).** Return to the administrator session and open the
   resulting alert if generated. Show evidence and recorded decision context, then
   mark it reviewed. Open Event History and refresh Overview to show the counts.
5. **Close (1 minute).** Point out Detection Rules and the recovery status. Explain
   that recovery requires an explicit operator action, historical snapshots are
   unavailable for some older events, and this is not a production deployment.
   Sign out from both sessions.

For manual acceptance before the presentation, also verify administrator-only
routes reject the employee, check edit/archive/reactivate on synthetic content,
and inspect desktop and mobile widths, keyboard focus and timestamps. The display
uses Pakistan time; explicitly labeled date filters use UTC.
