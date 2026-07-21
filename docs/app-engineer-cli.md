# App Engineer Planning CLI

The Phase 2 CLI converts a structured Markdown product brief into a local, validated planning workspace. It does not build an app, contact an external service, create credentials, provision infrastructure, trigger EAS, or submit a release.

## Requirements and setup

Use Python 3.11 or newer from the repository root. No global installation or third-party package is required:

```powershell
python -m thoughtsnap_engineer --help
```

If `python` is not on `PATH`, invoke the Python 3.11+ executable by its full path. An optional editable install is `python -m pip install -e .`, but normal repository use does not require it.

## Product brief format

Use Markdown headings with non-empty content. Lists may use bullets or numbered items. The minimum headings are:

- Product Name
- Working Slug (lowercase kebab-case)
- Product Summary
- Target User
- Primary User Problem
- Core Value Proposition
- Target Platform: `ios`, `android`, `ios-and-android`, or `unknown`
- Core User Journey
- V1 Features
- Monetisation Model: `free`, `one-time-purchase`, `subscription`, or `unknown`
- Data and Privacy Expectations
- Backend Requirement: `required`, `not-required`, or `unknown`
- Authentication Requirement: `required`, `not-required`, or `unknown`
- AI Requirement: `required`, `not-required`, or `unknown`
- Release Goal
- Explicit Exclusions

`unknown` is deliberate: it remains unknown, creates an unresolved question, and defers dependent architecture. The engine never silently selects a product decision.

## Commands

```powershell
python -m thoughtsnap_engineer new --brief examples/sample-product-brief.md
python -m thoughtsnap_engineer validate --workspace workspaces/porchlight-checklist
python -m thoughtsnap_engineer status --workspace workspaces/porchlight-checklist
```

Use a different parent with `--workspace-root '.\local workspaces'`. Existing workspaces are never overwritten by default. Deliberate replacement requires both flags:

```powershell
python -m thoughtsnap_engineer new --brief examples/sample-product-brief.md --force --confirm-overwrite
```

Back up or review approved files first. The command replaces only the slug-named child directory beneath the selected workspace root.

## Output

Each workspace contains the original and normalized brief, product and architecture plans, app manifest, branch plan, assumptions, unresolved questions, four machine-readable handoffs, validation reports, and metadata. JSON documents use JSON; `.yaml` documents use deterministic JSON-compatible YAML 1.2 so the standard library can read and validate them without a dependency.

Validation checks required files, syntax, versioned schemas, manifest/slug and handoff/revision references, all six existing approval gates, and whether unknown or deferred decisions have matching questions. Syntax/schema/reference failures return exit code 2. Legitimate unresolved decisions are reported as blockers and warnings while the workspace remains structurally valid.

## Troubleshooting

- “missing required field”: add the named Markdown heading and content.
- “invalid value”: use the documented enum spelling exactly.
- “workspace already exists”: choose another root/slug, or deliberately use both overwrite flags.
- malformed JSON-compatible YAML: restore or regenerate the affected generated file.
- a blocked status: resolve the listed question or obtain the named narrow approval, then update the source planning record before downstream work.

## Schemas and Phase 3

Planning contracts are versioned under `schemas/v1/`. App Manifest v2 extends the existing v1 manifest for planning by adding explicit deferred states, normalized product evidence, authentication/AI decisions, and no-action metadata. It preserves the existing manual TestFlight rule and the six distinct approval gates. JSON handoffs operationalize `docs/agent-handoff-standard.md`; the four role schemas are profiles of the shared handoff contract.

Phase 3 may consume only a validated and approved workspace. It should read the manifest revision, resolve blockers, accept a bounded handoff, and then scaffold or implement in a separate authorised workflow. Phase 2 itself never performs those actions.

Current planning limitations: the Markdown parser intentionally supports the documented heading format rather than arbitrary prose; JSON-compatible YAML is emitted instead of presentation-oriented YAML; and planning approval recording is manual. Local read-only repository discovery is documented separately in `docs/repository-discovery.md`; no external integration is automated.
