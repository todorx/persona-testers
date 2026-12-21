# Pre-launch review

Treat the launch request as go-ahead for the standard local test plan. Skip the separate
plan confirmation. Existing device, build, installation and download permissions still apply.
Combine any necessary questions. Never publish a build or change production data.

1. Inspect project docs, routes, tests, paywall configuration and recent changes. Identify
   the target build, supported platforms, roles, primary outcomes and highest-risk changes.
   Run documented local lint, unit and integration checks when available and isolated.
   Record failures and unavailable checks. Do not start remote tests or use live services.
2. Generate the plan for every targeted platform, including unavailable ones. Pass each
   distinct critical journey as a separate argument with its expected outcome. Put safe
   fixture instructions and verified environment details in the brief. Never include secrets.
   Use synthetic accounts unique to each worker. If no billing exists, document the evidence.
   Tell the user the scope and time estimate using five workers per platform, up to 100
   actions each. Only dispatch workers for available targets. Leave missing workers in the plan.

```bash
python3 "<skill dir>/scripts/make_run.py" launch persona-results/<run> --platforms ios,android \
  --brief "<build, test environment and fixtures>" --journey "<task and expected result>"
```

3. Use the fleet workflow. After merging, review evidence and every n/a. Add the build,
   automated test results, remaining hardware and release checks to SUMMARY.md. Include
   upgrades from the previous version, actual store billing, real devices, supported locales,
   performance, accessibility with assistive technology, privacy disclosures and store metadata.
   Identify which were verified separately. Keep unverified items visible.
4. Lead with HOLD for failed checks, major defects or failing project tests. Use INCOMPLETE
   for missing evidence, unavailable targets or outstanding required checks. Otherwise report
   PLANNED CHECKS PASSED. Downgrade the generated verdict in the summary when external checks
   warrant it. Give the top risks, exact retest steps and summary path. Never claim store
   approval or complete coverage.
