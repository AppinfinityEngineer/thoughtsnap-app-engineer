# Repository Discovery Prompt

```text
Inspect the existing ThoughtSnap Labs repositories supplied to you and produce a read-only reuse inventory. Do not modify source repositories.

Use `python -m thoughtsnap_engineer discover --repo <local-path>` for the deterministic Phase 3A inventory, then validate it with `python -m thoughtsnap_engineer discovery-status --report <report-path>`. Treat generated status `discovered` as unapproved.

Search for:
- React Native, Expo, TypeScript, Expo SDK, and native-module versions
- onboarding flows and their loading/error/interruption states
- paywalls, IAP provider adapters, entitlements, restore flow, and disclosures
- analytics taxonomy, provider adapters, consent, and privacy controls
- LiveOps/remote configuration, cached defaults, rollout, and kill switches
- local persistence, offline queues, conflict handling, and CloudKit/iCloud sync
- FastAPI services, Render configuration, MongoDB models/indexes, and migrations
- GitHub Actions, EAS profiles, manual TestFlight workflows, Expo Updates, and rollback
- tests, evals, accessibility evidence, incidents, App Review outcomes, and licences

For each candidate record:
- repository, path, and immutable commit
- purpose and public interface
- dependencies and configuration surface
- secrets, identifiers, branding, or app coupling to remove
- supported platforms and Expo/native compatibility
- tests, accessibility, privacy, security, and release evidence
- known bugs and production history
- recommended action and review status; never set `approved` automatically
- extraction work, owner, and risks

Prefer rg and repository-native tooling. Do not access production data, copy credentials, or infer approval. Return a comparison table, recommended source for each reusable system, rejected alternatives with reasons, and proposed component-catalogue entries.
```
