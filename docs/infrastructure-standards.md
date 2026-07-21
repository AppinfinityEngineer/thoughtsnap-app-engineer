# Infrastructure Standards

Infrastructure exists only to support an approved app architecture. Prefer declarative, reviewable, reproducible configuration and official provider APIs or CLIs.

## Environments

- Keep local, staging, and production configurations and data isolated.
- Staging GitHub, Render, and MongoDB Atlas resources may be provisioned automatically only when the app manifest requires them and the action stays within an approved free or existing tier.
- Production provisioning, paid-tier changes, new billing commitments, destructive operations, and production migrations require explicit owner approval.
- A staging approval never authorises production.

## Controls

- Use least privilege, named service identities, protected environments, audit logs, and secret rotation.
- Never store credentials in Git, handoffs, manifests, logs, screenshots, or fixtures.
- Record resource owner, purpose, region, data class, estimated cost, backup plan, and teardown plan.
- Plan rollback before applying a material change. Back up and verify recovery before destructive data changes.
- Detect drift and document manual changes.

## Provider defaults

Use GitHub and GitHub Actions for source and automation, Render for justified FastAPI services, MongoDB Atlas for justified shared server data, and Expo EAS for mobile build and submission. CloudKit configuration follows Apple entitlement and environment separation requirements.

Browser automation is not an infrastructure control plane. Use it only if no adequate official API or CLI exists, document the limitation, and require approval when it would affect production or billing.
