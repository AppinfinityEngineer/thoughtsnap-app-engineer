# Expo App Template Contract

This directory defines the next production starter for ThoughtSnap Labs mobile apps. Until executable starter code is added, bootstrap a new app with the current supported Expo tooling, React Native, and strict TypeScript, then record exact versions in the app repository.

The completed starter must include:

- typed environment configuration with no bundled secrets;
- feature-oriented source layout and platform/vendor adapter boundaries;
- local-first persistence hooks and explicit sync interfaces;
- reusable onboarding, hard paywall, entitlement, analytics, and LiveOps integration points;
- navigation plus loading, empty, error, offline, and recovery primitives;
- accessibility defaults and representative component tests;
- formatting, lint, strict type checks, unit/integration tests, and eval hooks;
- EAS development, preview, and production profiles;
- a runtime-version and Expo Updates rollback policy;
- GitHub Actions CI that does not invoke EAS Build on normal commits;
- a separate manual TestFlight workflow using `workflow_dispatch` and a protected environment.

Use App Store-compliant IAP for digital access, include restore purchases, and keep product identifiers configurable. Native modules require architectural justification and a compatible EAS development build.

Bootstrap completion requires an app manifest, initial decision record, threat/data-flow notes, selected catalogue entries, and App Engineer handoff. Do not create credentials or connect external services during template bootstrap.
