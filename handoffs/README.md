# Handoffs

This directory is the central repository's guidance area. Product repositories store active handoffs here using:

```text
handoffs/YYYY-MM-DDTHHMMZ-from-to-topic.md
```

Every handoff follows `docs/agent-handoff-standard.md`, references the exact app-manifest revision, and contains no secrets. The Operations Manager coordinates state; the receiving agent explicitly accepts, rejects, or requests correction.

Suggested lifecycle:

```text
Operations Manager -> App Engineer -> Builder -> Reviewer -> Visual QA
                                      |                    |
                                      +-> Infrastructure   +-> Release
App Marketing ---------------------------------------------> Release
All agents ------------------------------------------------> Knowledge
```

The diagram is sequencing guidance, not authority. Approval records remain independent, narrowly scoped evidence. A handoff cannot grant production, billing, destructive, App Review, or public-release authority.
