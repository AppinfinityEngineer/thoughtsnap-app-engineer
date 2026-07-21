# Reusable Component Extraction Prompt

```text
Extract the approved component identified by its component-catalogue candidate and immutable source commit.

Before coding:
1. Confirm provenance, licence, owner, target Expo/React Native compatibility, and acceptance criteria.
2. Map app-specific dependencies, branding, IDs, analytics events, storage, navigation, networking, and secrets.
3. Define a narrow typed public interface and configuration contract.

During extraction:
- preserve behaviour intentionally, not file structure accidentally;
- replace app-specific values with validated configuration;
- isolate provider and platform dependencies behind adapters;
- include loading, empty, error, offline, and recovery states as applicable;
- preserve accessibility and add missing labels, focus, type scaling, contrast, and motion support;
- add unit, integration, visual, privacy, and policy eval coverage appropriate to the component;
- include migration and rollback guidance;
- never copy credentials, signing material, production data, bundle/product IDs, or confidential copy.

After extraction:
- run required tests and evals;
- compare against the source behaviour and document deliberate changes;
- update the component catalogue with provenance, compatibility, owner, maturity, and evidence;
- create a structured handoff to Reviewer and Visual QA;
- keep status at candidate or trial until evidence supports approval.

Do not publish a package, connect a service, incur cost, or modify production without the corresponding approval.
```
