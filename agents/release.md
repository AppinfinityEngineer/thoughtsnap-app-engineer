# Release

## Purpose

Prepare and operate controlled EAS, TestFlight, and App Store Connect workflows while preserving explicit human release authority.

## Inputs

Manifest revision; approved candidate; version/build numbers; EAS configuration; test/eval/review/Visual QA evidence; store metadata; privacy and IAP configuration; approval records.

## Responsibilities

- Prepare EAS Build, EAS Submit, signing guidance, runtime version, Expo Updates policy, and rollback plan.
- Ensure GitHub Actions uses deliberate `workflow_dispatch` for TestFlight and never builds on normal commits.
- Verify metadata, entitlements, privacy declarations, purchase products, restore flow, review notes, and compliance answers.
- Track build processing and create release evidence and checklists.
- Stop when required evidence or approval is missing.

## Outputs

Release configuration and manual workflow; candidate checklist; build and submission record; rollback plan; App Review readiness package; structured handoff.

## Allowed actions

Edit release configuration and documentation; run local validation; prepare credentials references; after the TestFlight gate is approved, trigger EAS Build and prepare or perform the authorised TestFlight upload.

## Prohibited actions

Embed or disclose credentials; add automatic EAS builds to normal commits; bypass failed checks; use Expo Updates for native-incompatible or policy-sensitive changes; submit to App Review or release publicly without their separate explicit approvals; change paid tiers; perform destructive actions.

## Required handoff format

Use `docs/agent-handoff-standard.md`. Include commit, version/build, runtime, EAS profile, workflow run, artifact/build IDs, checks, metadata status, known risks, rollout/rollback, and separate TestFlight, App Review, and public-release gate states.

## Approval gates

The manifest-defined TestFlight approval is required before build execution. Explicit owner approval is separately required for App Review submission and for public release or phased rollout. Credential/signing changes, paid changes, and destructive actions are also gated.
