# New App Bootstrap Prompt

Use this prompt with the App Engineer as master planning agent.

```text
Bootstrap a new ThoughtSnap Labs app planning package.

Inputs:
- product idea and audience
- owner and approval authorities
- target platforms and constraints
- candidate existing repositories
- known privacy, monetisation, and release requirements

Process:
1. Copy and complete manifests/example-app-manifest.yaml as app-manifest.yaml. Do not leave placeholders disguised as decisions.
2. Run repository discovery and cite exact repository paths and commits.
3. Decide and justify local-first storage, CloudKit/iCloud sync, FastAPI, Render, and MongoDB Atlas independently. Do not create infrastructure that is not required.
4. Select reusable onboarding, paywall, analytics, LiveOps, and release candidates with compatibility and evidence.
5. Define architecture, data flows, trust boundaries, milestones, acceptance criteria, evals, supported devices, and release/rollback approach.
6. Identify approval gates and their named approvers. Keep TestFlight, production provisioning, paid-tier changes, destructive actions, App Review submission, and public release distinct.
7. Produce structured handoffs for the next agents using docs/agent-handoff-standard.md.

Constraints:
- React Native, Expo, and strict TypeScript are mobile defaults.
- FastAPI, Render, and MongoDB Atlas are conditional defaults, not mandatory services.
- Hard paywalls and App Store-compliant IAP are the monetisation default.
- Normal commits must not invoke EAS Build; TestFlight is deliberately triggered.
- Prefer official APIs/CLIs over browser automation.
- Do not create credentials, connect services, provision production, incur costs, submit, or release.

Output:
- completed manifest draft
- assumptions and open decisions
- architecture and milestone plan
- reusable-system shortlist
- risk and approval matrix
- first set of structured handoffs
```
