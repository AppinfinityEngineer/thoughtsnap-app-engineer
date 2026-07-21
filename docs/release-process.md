# Release Process

## Release channels

Development builds support engineering. Preview builds support internal validation. TestFlight supports controlled external validation. App Store production is a separate, explicitly approved release channel.

## Required sequence

1. Freeze the candidate scope and version; update the app manifest and release notes.
2. Confirm CI, tests, evals, security review, privacy declarations, and Visual QA evidence.
3. Confirm signing, bundle identifier, runtime version, EAS profiles, App Store Connect record, IAP products, and subscription metadata without exposing credentials.
4. Obtain the manifest-defined approval to create a TestFlight build.
5. Deliberately invoke the manual GitHub Actions workflow (`workflow_dispatch`) or approved operator command. Normal commits never trigger EAS Build.
6. Use EAS Build to create the binary and EAS Submit to prepare or upload it to App Store Connect.
7. Validate processing, export compliance, privacy data, purchase sandbox behaviour, restore purchases, and TestFlight notes.
8. Record build identifiers, evidence, issues, and rollback options in the release handoff.
9. Obtain separate explicit owner approval before App Review submission.
10. After approval and review, obtain separate explicit owner approval before public release or phased rollout.

## Expo Updates

Use Expo Updates only when the installed runtime is compatible and the change is policy-compliant. Do not use an update to bypass review for native capabilities, permissions, entitlements, purchase behaviour, or material product changes. Define rollout, monitoring, rollback, and runtime-version policy.

## Stop conditions

Stop for failed required checks, unresolved high-risk review findings, missing privacy or purchase metadata, uncertain signing provenance, unexplained crash regressions, unavailable rollback, or absent approval evidence. Never infer release approval from silence or a prior environment's approval.
