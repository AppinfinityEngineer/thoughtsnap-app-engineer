# Decisions

## Decision record template

```markdown
## ADR-NNNN: Title

- Status: proposed | accepted | superseded
- Date: YYYY-MM-DD
- Owners: names or roles
- Manifest/app scope: central | app id and revision
- Evidence: links to code, evals, incidents, or research

### Context
### Decision
### Consequences
### Alternatives considered
### Security, privacy, cost, and release impact
### Revisit trigger
```

## ADR-0001: Adopt an explicit manifest and gated agent operating model

- Status: accepted
- Date: 2026-07-21
- Owners: ThoughtSnap Labs owner; Operations Manager
- Manifest/app scope: central
- Evidence: initial Engineering OS repository

### Context

ThoughtSnap Labs needs multiple specialised agents to move quickly without confusing plans, implementation, infrastructure authority, and release authority.

### Decision

Each app uses a validated app manifest as its source of truth. The App Engineer owns master planning; the Operations Manager coordinates structured handoffs. Specialist agents have explicit allowed and prohibited actions. Staging resources may be automated when required, while production provisioning, paid-tier changes, destructive actions, App Review submission, and public release require explicit owner approval. TestFlight is deliberately triggered and manifest-gated.

### Consequences

Work is traceable and authority is narrow, with additional manifest and handoff maintenance. Automation must fail closed when evidence or approval is missing.

### Alternatives considered

Unstructured chat coordination was rejected because decisions and approvals would be difficult to audit. A single all-powerful agent was rejected because it would combine incompatible duties and risk accidental external changes.

### Security, privacy, cost, and release impact

The model reduces unintended production, billing, privacy, and release changes. Handoffs and manifests must remain free of secrets and unnecessary personal data.

### Revisit trigger

Revisit after the first app reaches TestFlight or if the workflow creates unresolved ownership gaps.
