# Architecture Decision Record

Statuses: `required`, `not_required`, `deferred`, or `approval_required`.

## react-native-expo

- Status: `required`
- Rationale: Repository mobile default fits the stated mobile target.
- Evidence: Target platform: ios
- Risks: Native capabilities may require a development build.
- Downstream impact: Builder uses React Native, Expo, and strict TypeScript once approved.

## local-first

- Status: `required`
- Rationale: The brief explicitly expects useful device-local or offline behaviour.
- Evidence: Data/privacy and journey: Routine names and checklist items are private user-authored data. Store them on-device, collect no account identity, exclude content from analytics, provide deletion, and disclose optional iCloud sync before it is enabled.
- Risks: Data loss or conflict if persistence semantics are incomplete.
- Downstream impact: Builder defines local persistence, backup, deletion, and recovery.

## backend

- Status: `not_required`
- Rationale: Preserve the brief's explicit backend requirement without inferring infrastructure.
- Evidence: Backend requirement: not-required
- Risks: Shared or trusted features would require this decision to be revisited.
- Downstream impact: Infrastructure may proceed only when required and approved.

## fastapi

- Status: `not_required`
- Rationale: FastAPI is the repository default only for a justified backend.
- Evidence: Backend requirement: not-required
- Risks: Adding FastAPI without a justified backend would create avoidable operations.
- Downstream impact: Builder adds no backend when not required.

## mongodb-atlas

- Status: `not_required`
- Rationale: Atlas is conditional on a shared server-side data model and needs separate confirmation.
- Evidence: Backend requirement: not-required
- Risks: Unnecessary shared storage increases privacy and operational cost.
- Downstream impact: Infrastructure must not provision Atlas without an approved data model.

## cloudkit-icloud

- Status: `approval_required`
- Rationale: Optional Apple cloud sync is a product and privacy choice.
- Evidence: Brief cloud-sync evidence: present
- Risks: Account availability, conflicts, deletion, and platform scope need definition.
- Downstream impact: Builder keeps sync behind an interface; Infrastructure does not provision it.

## authentication

- Status: `not_required`
- Rationale: Preserve the stated authentication requirement.
- Evidence: Authentication requirement: not-required
- Risks: Future account-owned or shared data would require this decision to be revisited.
- Downstream impact: Builder implements no identity flow until this is required.

## ai-provider-proxy

- Status: `not_required`
- Rationale: AI and any provider/proxy must be justified by the product brief.
- Evidence: AI requirement: not-required
- Risks: Future AI scope would require privacy, cost, latency, and secret-handling review.
- Downstream impact: No AI integration or credentials may be created while deferred or not required.

## analytics

- Status: `required`
- Rationale: The brief requests analytics.
- Evidence: Analytics evidence: present
- Risks: Event collection can exceed user expectations without minimisation.
- Downstream impact: Builder uses a typed, privacy-reviewed event contract only when defined.

## liveops

- Status: `not_required`
- Rationale: No dynamic remote configuration need is established.
- Evidence: No LiveOps requirement in the brief.
- Risks: Adding remote configuration would create unnecessary policy and failure risk.
- Downstream impact: Builder uses static safe defaults for v1.

## subscription-iap

- Status: `deferred`
- Rationale: Digital paid access uses App Store-compliant IAP.
- Evidence: Monetisation model: unknown
- Risks: Pricing, entitlement, restore, and disclosures need approval and testing.
- Downstream impact: Builder plans an entitlement boundary; Release requires configured products.

## offline-behaviour

- Status: `required`
- Rationale: Offline behaviour follows the local-first expectation.
- Evidence: Local/offline evidence: present
- Risks: Unclear offline writes can cause silent data loss.
- Downstream impact: Acceptance criteria cover offline, reconnection, and recovery.

## sensitive-data

- Status: `required`
- Rationale: The brief indicates private or sensitive information.
- Evidence: Routine names and checklist items are private user-authored data. Store them on-device, collect no account identity, exclude content from analytics, provide deletion, and disclose optional iCloud sync before it is enabled.
- Risks: Classification may change after privacy review.
- Downstream impact: Reviewer verifies storage, logging, retention, and deletion.

## infrastructure

- Status: `approval_required`
- Rationale: Infrastructure follows only approved backend or sync needs.
- Evidence: Backend=not-required; optional cloud sync=yes
- Risks: Provisioning before approval violates the operating model.
- Downstream impact: Infrastructure handoff is blocked or no-op until requirements and gates allow work.

## release-approval-gates

- Status: `approval_required`
- Rationale: Existing Engineering OS gates remain mandatory and distinct.
- Evidence: Repository release and approval standards.
- Risks: One approval cannot be reused for another gate.
- Downstream impact: TestFlight, production, paid changes, destructive actions, App Review, and public release remain pending.
