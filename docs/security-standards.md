# Security Standards

## Baseline

Minimise data and privileges. Model threats for authentication, payments, sync, sharing, integrations, and sensitive data. Classify data in the app manifest and document retention, deletion, export, and incident ownership.

## Secrets and identity

- Never commit credentials, tokens, certificates, provisioning profiles, private keys, connection strings, or production data.
- Use approved secret stores and environment protections. Separate staging and production identities.
- Use least privilege, short-lived credentials where possible, MFA for human operators, and auditable access.
- Redact secrets and personal data from logs, analytics, handoffs, screenshots, and support artefacts.

## Application security

- Validate all external data and enforce authorisation server-side.
- Store sensitive device data using platform-secure facilities; do not rely on obscurity or client-only checks.
- Encrypt transport and use provider-supported encryption at rest.
- Review dependencies, lockfiles, native permissions, deep links, WebViews, file handling, and update channels.
- Rate-limit exposed services and protect against replay, enumeration, injection, and abusive resource use.

## Purchases and privacy

Use App Store-compliant IAP for digital goods. Treat client purchase results as untrusted where server-side verification is required. Support restoration and do not log transaction secrets. Keep App Store privacy answers, in-app disclosures, analytics collection, and actual behaviour consistent.

## Vulnerabilities and incidents

Security findings include severity, affected versions, exploitability, owner, mitigation, and disclosure constraints. Do not place sensitive exploit details in public issues. Production compromise, suspected credential exposure, or destructive remediation requires owner escalation and an incident record.
