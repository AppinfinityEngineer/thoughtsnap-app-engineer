# Agent Handoff Standard

Handoffs are durable, reviewable records between agents. Store them as Markdown in an app repository under `handoffs/YYYY-MM-DDTHHMMZ-from-to-topic.md`. The Operations Manager owns sequencing and ensures the app manifest remains the source of truth.

## Required format

```markdown
---
handoff_id: "HO-YYYYMMDD-NNN"
app_id: "manifest app.id"
manifest_revision: "git commit or content hash"
from_agent: "agent name"
to_agent: "agent name"
status: "ready | blocked | needs-approval | accepted | completed"
created_at: "ISO-8601 UTC"
scope: "one-sentence bounded scope"
approval_gate: "gate id or none"
---

## Objective
## Context and source-of-truth links
## Completed work
## Files and resources changed
## Decisions and rationale
## Verification evidence
## Risks, assumptions, and open questions
## Required approvals
## Next actions and acceptance criteria
```

## Rules

- Reference exact manifest revision, files, pull requests, builds, and eval results; do not paste secrets.
- State incomplete work and uncertainty plainly. A receiver must not infer success from missing evidence.
- A `needs-approval` handoff identifies the action, environment, cost/destructive impact, approver, and rollback plan.
- The receiving agent records acceptance or rejection and any scope correction.
- Material architecture, privacy, monetisation, infrastructure, or release decisions also update the manifest and decision log.
- Builder handoffs identify the reusable-component catalogue revision inspected, selected approved component IDs, pending review requests, reasons for any new implementation, and licensing or attribution considerations. Discovery never implies approval.
- Chat messages may notify, but they do not replace the stored handoff.

## Approval evidence

Approval records include gate id, exact approved action, target environment, approver, timestamp, conditions, and evidence link. Approval is narrow, expires when its stated conditions change, and cannot be reused for a different environment or later release.
