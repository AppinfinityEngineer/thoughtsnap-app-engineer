# Engineering Standards

## Principles

Build the smallest architecture that meets the app manifest. Prefer typed boundaries, local-first behaviour, official APIs, reversible changes, observable failures, and reusable systems with explicit ownership. Defaults may be changed only through a recorded decision and manifest update.

## Source control and delivery

- Use GitHub with protected branches and pull requests once repository administration is approved.
- Keep changes small, scoped, and independently reviewable. Link each pull request to acceptance criteria and evals.
- Require passing formatting, lint, type checks, unit tests, security checks, and applicable evals before merge.
- Pin or constrain dependencies and review lockfile changes.
- Normal commits and merges must not invoke EAS Build or EAS Submit. Mobile distribution workflows use explicit manual dispatch.
- Prefer official APIs, SDKs, and CLIs. Browser automation requires a documented gap in the official interface and owner acceptance of its operational risk.

## Architecture

- React Native, Expo, and TypeScript are the mobile defaults.
- FastAPI is the backend default when server-side functionality is justified.
- Prefer local-first state for offline-capable, user-owned workflows. Define conflict, backup, deletion, and recovery behaviour.
- Use CloudKit/iCloud sync where Apple-centric private data and platform constraints make it suitable.
- Use MongoDB Atlas for shared server data only when the backend data model requires it.
- Isolate platform and vendor dependencies behind typed interfaces.
- Document material decisions in `knowledge/decisions.md` and the app repository's decision log.

## Code quality

- TypeScript uses strict mode; avoid `any` except at validated external boundaries.
- Validate external input at runtime. Define stable error types and user-safe messages.
- Keep business logic independent of UI and transport layers.
- Add tests with behaviour changes. Test success, failure, recovery, permissions, and offline behaviour where applicable.
- Instrument meaningful product events through a typed analytics contract without collecting unnecessary personal data.
- Treat onboarding, paywall, analytics, LiveOps, and release systems as reusable modules with app-specific configuration.

## Definition of done

A change is done when acceptance criteria pass, relevant automated tests and evals pass, required user states exist, telemetry and privacy implications are documented, documentation and manifest are current, review findings are resolved, and all applicable approval gates have evidence.
