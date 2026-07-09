# ADR-0010 — Local-first and cloud-native from one codebase

**Status:** Accepted

## Context
Two audiences pull in opposite directions: privacy-conscious individuals who want
everything on their machine (local models, no data egress), and teams/enterprises
who want a scalable managed service. Maintaining two codebases would be fatal to a
small team; a cloud-only design would abandon the local-first promise (and a key
privacy differentiator).

## Decision
Ship **one codebase** that runs in multiple **deployment profiles** (local single-
node, self-hosted, managed cloud, hybrid) selected by configuration. Every
external dependency is behind an interface with a **local implementation**: event
bus (in-proc vs. NATS), blob store (local dir vs. S3), secrets (keychain vs.
manager), models (Ollama vs. hosted). **No component may take a cloud-only hard
dependency without a local fallback.** The same container images and config schema
run everywhere.

## Consequences
- **Positive:** privacy/on-prem is first-class; one code path to maintain and
  test; a strong differentiator; smooth "start local, grow to cloud" story.
- **Negative:** every capability must be designed with a local fallback, which
  constrains some cloud-native shortcuts; testing across profiles adds matrix
  cost (mitigated by the interface + conformance-test approach).

## Alternatives considered
- **Cloud-only:** rejected — abandons local-first requirement and privacy edge.
- **Separate local & cloud codebases:** rejected — unmaintainable for the team;
  guaranteed drift.
