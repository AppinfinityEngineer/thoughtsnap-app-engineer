# Backend Standards

FastAPI is the default server framework, but a backend is created only when the approved architecture needs trusted computation, shared data, integrations, or cross-device services not suited to CloudKit.

## Service design

- Use typed request and response models and publish an OpenAPI contract.
- Version externally consumed APIs and preserve compatibility deliberately.
- Separate routing, domain logic, and persistence. Inject external dependencies.
- Validate authentication, authorisation, ownership, and input at every boundary.
- Make retryable mutations idempotent and use bounded timeouts for dependencies.
- Return stable machine-readable errors without leaking internals.

## Data

MongoDB Atlas is the default shared document database when the data model warrants it. Define indexes, retention, backup, restore, deletion, and migration strategy before production. Use least-privilege database users and separate staging from production.

## Operations

Render is the default hosting platform. Services expose health and readiness endpoints, structured logs, request correlation, safe metrics, and actionable alerts. Configuration is environment-based and secrets stay in approved secret stores. Staging may be provisioned automatically when authorised by the manifest; production provisioning requires owner approval.

## Testing and security

Test domain logic, API contracts, authentication and authorisation failures, persistence integration, migrations, rate limits, and dependency failures. Run dependency and static security checks. Never use production personal data in staging or tests.
