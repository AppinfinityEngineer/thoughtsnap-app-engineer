# FastAPI Backend Template Contract

Use this template only when the app manifest selects `architecture.backend: fastapi`. A local-first or CloudKit app does not receive a backend merely because this template exists.

The completed starter must include:

- modern Python and FastAPI with locked dependencies;
- typed settings loaded from environment variables and validated at startup;
- routing, domain, and persistence boundaries;
- OpenAPI contract and stable error response model;
- authentication/authorisation extension points and ownership checks;
- health and readiness endpoints, structured logging, and request correlation;
- bounded timeouts, idempotency strategy, and safe retry guidance;
- unit, API contract, security, and persistence integration tests;
- container and Render staging blueprint using secret references;
- optional MongoDB Atlas adapter with indexes, migration approach, backup, retention, and deletion notes;
- GitHub Actions formatting, typing, tests, dependency scanning, and build validation.

Staging may be provisioned by Infrastructure when the architecture requires it and the manifest authorises the tier. Production, paid changes, destructive migrations, and credentials require explicit owner approval. Never use production data in local or staging environments.
