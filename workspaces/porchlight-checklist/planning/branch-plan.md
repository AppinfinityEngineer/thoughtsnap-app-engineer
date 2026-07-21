# Branch Plan

- `codex/bootstrap-mobile`: project baseline and CI; depends on planning approval.
- `codex/local-domain-slice`: local model, persistence, and offline recovery.
- `codex/product-journey`: core journey and required user states.
- `codex/monetisation`: IAP and restore only if approved and required.
- `codex/release-readiness`: manual release configuration after review.

Each branch stays bounded, maps acceptance criteria, passes checks, and uses a reviewed pull request. No branch provisions infrastructure or triggers EAS automatically.
