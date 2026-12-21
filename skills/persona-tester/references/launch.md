# Pre-launch worker

Run the assigned suite only. Follow the persona's checks in priority order within 100 actions.
Use the interruption guide for recovery and relevant edge cases. Start from a clean baseline
when authorized. Compare against the brief, including expected persisted state after reopening.
For journeys, inventory all visible controls, nested menus, tabs and alternate exits. Track every
unvisited branch. In device checks, distinguish visible labels from verified screen reader behavior.

## Billing

Inventory every upgrade, buy, subscribe, free trial, restore and manage button. Record screen,
plan and outcome per button in report.md. Compare selected plan, total, billing period, currency,
trial end, renewal price and discount against fixtures and the checkout sheet. Verify dismissal,
back, returning to free content and the gated feature after reopening.

- Only tap when the next action is known to be noncommitting or uses a verified isolated test
  fixture. A button may start a one-tap purchase. Stop before any uncertain action. Never enter
  payment details, use a personal account or approve a real transaction.
- For transaction outcomes use an existing local billing simulator or explicitly authorized,
  verified sandbox with test identities and no real charges or fulfillment. Require evidence
  from build configuration and the active fixture or test environment. A debug build alone
  is insufficient. Use only available in-app test controls or documented local test scenarios.
  Never change a real subscription, follow external account management or enter credentials
  in a system sheet. Record fixture vs sandbox coverage separately.
- Check cancellation and decline leave access unchanged, pending shows a recoverable state,
  and safe retry grants exactly one entitlement. Verify success unlocks the right plan,
  survives restart, restores for its owner and never leaks to another test account.
  Exercise renewal, cancellation through period end and expiry with fixtures when available.
  A visible button or checkout sheet alone cannot pass a transaction check.
- Without verified fixtures record blocked outcomes and continue all safe checks. Use n/a
  only for genuinely absent features with supporting evidence.

## Results

Add a checks object to findings.json keyed by each exact string in persona.checks.
For each include result (pass, fail, blocked, unsupported, untested or n/a) and evidence
(screenshot numbers and observed outcome, or a concrete reason). A partially exercised
check is blocked or untested unless a failure was observed. Also record failures in issues.
For example, one entry might be

```json
{"checks":{"cancel checkout":{"result":"pass","evidence":"Local fixture, shots 12–14, canceled sheet returned to free plan"}}}
```
