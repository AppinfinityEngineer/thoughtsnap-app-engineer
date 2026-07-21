# ThoughtSnap Labs Engineering OS

This repository is the source of truth for how ThoughtSnap Labs plans, builds, reviews, releases, operates, and learns from mobile products. It contains standards, agent contracts, reusable-system catalogues, app-manifest schemas, bootstrap templates, prompts, and structured handoff guidance. It contains no product credentials and does not provision external services by itself.

## Operational App Engineer CLI

Phase 2 provides a Python 3.11+ standard-library planning engine. From the repository root:

```powershell
python -m thoughtsnap_engineer new --brief examples/sample-product-brief.md
python -m thoughtsnap_engineer validate --workspace workspaces/porchlight-checklist
python -m thoughtsnap_engineer status --workspace workspaces/porchlight-checklist
python -m thoughtsnap_engineer discover --repo "C:\path\to\local-repository"
python -m thoughtsnap_engineer catalogue
python -m thoughtsnap_engineer discovery-status --report discovery/reports/latest
```

It creates only a planning pack. It does not scaffold applications, create repositories or credentials, contact providers, provision infrastructure, trigger builds, or submit releases. See [the CLI guide](docs/app-engineer-cli.md) for the brief contract, Windows setup, output structure, safe overwrite controls, troubleshooting, schemas, limitations, and Phase 3 handoff.

## Defaults

- Mobile: React Native, Expo, and TypeScript.
- Delivery: Expo EAS Build, EAS Submit, and Expo Updates where the update is policy-compliant and native-compatible.
- Backend: FastAPI, deployed to Render only when a backend is justified.
- Data: local-first where suitable; CloudKit/iCloud sync for Apple-centric private user data where suitable; MongoDB Atlas when shared server-side data is required.
- Source and automation: GitHub and GitHub Actions.
- Commercial model: hard paywalls with App Store-compliant in-app purchase and subscription handling.
- Reusable systems: onboarding, paywall, analytics, LiveOps, and release workflows.
- Release posture: normal commits never trigger EAS builds. TestFlight builds use a deliberate manual workflow trigger.
- Integration posture: official APIs and CLIs are preferred over browser automation.

These are defaults, not excuses to add unnecessary infrastructure. Every app records justified deviations in its app manifest and architecture decisions.

## How the agents work together

The app manifest is the product-level source of truth. The Operations Manager coordinates work and maintains structured handoffs. The App Engineer is the master planning agent and converts the manifest into an approved architecture, milestones, risks, and agent assignments. The Builder implements scoped work and tests in pull requests. The Reviewer independently checks architecture, security, tests, and evals. Visual QA checks user-visible states and accessibility. Infrastructure provisions only architecture-required staging resources within its authority. Release prepares the EAS, TestFlight, and App Store Connect path. App Marketing writes store and launch copy as text files. Knowledge records durable lessons and outcomes.

Every transfer follows [the handoff standard](docs/agent-handoff-standard.md) and is stored under `handoffs/` in an app repository. Agents must not silently expand scope or bypass an approval gate.

## Idea to TestFlight

1. **Intake:** Operations Manager creates an app manifest from `manifests/example-app-manifest.yaml`, captures product intent, data classification, monetisation, infrastructure needs, and approval owners.
2. **Discovery:** App Engineer runs repository discovery, identifies reusable components, proposes architecture, defines acceptance criteria and evals, and obtains approval for any gated choices.
3. **Bootstrap:** Builder starts from the Expo template, imports approved reusable systems, and opens small, testable pull requests.
4. **Build:** Builder implements product slices with tests, analytics contracts, loading/empty/error states, and manifest updates where decisions change.
5. **Review:** Reviewer checks architecture, security, tests, evals, privacy, and release risk. Visual QA checks onboarding, paywall, loading, empty, error, and accessibility states on supported devices.
6. **Infrastructure:** Infrastructure creates staging GitHub, Render, or MongoDB resources only if the approved architecture requires them. Production provisioning and paid-tier changes require owner approval.
7. **Release preparation:** Release configures EAS profiles, signing guidance, metadata, privacy declarations, and a manually dispatched TestFlight workflow. App Marketing prepares store copy. No normal commit starts an EAS build.
8. **TestFlight:** An authorised operator deliberately triggers the TestFlight workflow after required checks and approval gates pass. Release may prepare EAS Submit, but App Review submission and public release each require explicit owner approval.
9. **Learning:** Knowledge records App Review outcomes, defects, architecture lessons, and conversion learnings, then proposes updates to standards and reusable assets.

## Starting a new app

1. Copy `manifests/example-app-manifest.yaml` into the new app repository as `app-manifest.yaml` and replace every placeholder.
2. Run the `prompts/repository-discovery.md` workflow across candidate source repositories.
3. Have the App Engineer produce the plan and initial structured handoff.
4. Bootstrap with `templates/expo-app/`; add `templates/fastapi-backend/` only if the manifest justifies server infrastructure.
5. Register selected reusable systems in `components/component-catalogue.yaml` and required quality checks in `evals/eval-catalogue.yaml`.
6. Require reviews and approvals described in the manifest before staging provisioning or TestFlight execution.

## Reusable component discovery

Phase 3A adds local-only, read-only repository discovery for onboarding, paywall, purchases, analytics, LiveOps, persistence, sync, API, backend, deployment, testing, release, and UI candidates. Multiple explicitly supplied Windows paths can be scanned in one run. Secret-bearing paths, dependency trees, build output, Git object data, binaries, caches, and oversized files are excluded before content analysis. Reports contain concise file/symbol/dependency evidence and confidence-scored similarity findings, never full source files or automatic approval.

New candidates enter `discovery/catalogue/reusable-component-catalogue.json` as `discovered`. Owner or Reviewer approval is required before Builder reuse. Builder must inspect the catalogue, prefer compatible approved components, request review for unapproved candidates, explain new implementations, avoid blind copying, and preserve licensing and attribution. See [Local Repository Discovery](docs/repository-discovery.md) for PowerShell examples, output contracts, exclusions, review lifecycle, and limitations. Extraction remains a later, separately approved workflow described by `prompts/reusable-component-extraction.md`.

## Approval gates

The manifest names the owner and records approvals. Agents may automatically make reversible local changes, run tests, create documentation, and provision architecture-required staging resources. Explicit owner approval is required before:

- production infrastructure provisioning or production data migration;
- creating or changing paid service tiers, budgets, or billing commitments;
- destructive or irreversible actions;
- credentials, signing, or production-secret changes;
- App Review submission;
- public App Store release or production rollout.

TestFlight execution is always deliberate and manual; its exact required approver is declared in the app manifest. Approval for one gate does not imply approval for another.

## Repository map

- `docs/`: engineering, platform, security, release, and handoff standards.
- `agents/`: bounded contracts for each operating agent.
- `components/`: reusable-system registry.
- `evals/`: quality evaluation registry.
- `manifests/`: app source-of-truth schema and example.
- `schemas/`: versioned executable Phase 2 planning contracts.
- `thoughtsnap_engineer/`: local planning and read-only discovery CLI package.
- `discovery/`: generated local reports and combined catalogue (created by the discovery commands).
- `examples/`: fictional product-brief input.
- `workspaces/`: generated planning packs.
- `templates/`: bootstrap guidance for apps, backends, and store copy.
- `prompts/`: repeatable discovery and extraction workflows.
- `handoffs/`: structured cross-agent work records.
- `knowledge/`: decisions and reusable learning.

## Next implementation milestones

1. Validate the operating model on the first app and refine the manifest from observed gaps.
2. Build a production-ready Expo starter with typed configuration, test harnesses, CI, and manual EAS workflows.
3. Extract and certify reusable onboarding, paywall, analytics, and LiveOps packages from existing repositories.
4. Build the FastAPI service starter with authentication, observability, migrations, and Render staging blueprint.
5. Add executable schema, catalogue, security, accessibility, and release-policy checks to GitHub Actions.
6. Establish conversion and App Review feedback loops that update the knowledge base and eval catalogue.

## Safety

Never commit credentials, signing assets, API keys, production data, or personal data. This initial repository documents integrations but does not connect GitHub, Expo, Render, MongoDB Atlas, CloudKit, or App Store Connect.
