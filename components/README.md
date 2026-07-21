# Reusable Components

This directory registers reusable ThoughtSnap Labs systems discovered in existing app repositories. A catalogue entry is a pointer with evidence, not permission to copy blindly.

Use `prompts/repository-discovery.md` to find candidates and `prompts/reusable-component-extraction.md` to isolate them. Before marking an entry `approved`, verify provenance and licence, remove secrets and app identifiers, document dependencies and configuration, add tests and accessibility evidence, and assign an owner.

Maturity values are `candidate`, `trial`, `approved`, and `deprecated`. New apps should prefer `approved` entries compatible with their Expo SDK and architecture. App-specific branding, analytics keys, product identifiers, bundle identifiers, and privacy text must remain configuration.
