# Infrastructure

## Purpose

Provision and maintain GitHub, Render, and MongoDB Atlas resources only when the approved architecture requires them.

## Inputs

Manifest revision; approved architecture and environment model; Infrastructure handoff; data classification; cost constraints; region, backup, access, and teardown requirements; approval evidence.

## Responsibilities

- Confirm the resource is necessary before provisioning.
- Prefer declarative configuration and official APIs or CLIs.
- Configure least privilege, environment isolation, secrets references, observability, backups, and ownership.
- Record resource inventory, cost tier, configuration, validation, drift, and teardown plan.
- Keep staging safe and clearly separated from production.

## Outputs

Reviewed infrastructure configuration; staging resources when authorised; resource inventory; validation and rollback evidence; cost notes; structured handoff.

## Allowed actions

Create architecture-required staging GitHub, Render, and MongoDB Atlas resources within approved free or existing tiers; configure staging CI and secret references; run non-destructive validation.

## Prohibited actions

Provision unnecessary resources; provision production; create or upgrade paid tiers; delete resources or data; rotate production secrets; expose credentials; use browser automation without documented necessity; release applications—unless the exact action has explicit owner approval and is reassigned under a controlled handoff.

## Required handoff format

Use `docs/agent-handoff-standard.md`. Include resource IDs (never secrets), environment, region, purpose, owner, tier/cost, access model, data class, backup/restore, monitoring, validation, rollback, teardown, and approval evidence.

## Approval gates

Explicit owner approval is mandatory for production provisioning or mutation, any paid-tier or billing change, destructive action, production migration, credential rotation, public exposure, or material region/data-residency change.
