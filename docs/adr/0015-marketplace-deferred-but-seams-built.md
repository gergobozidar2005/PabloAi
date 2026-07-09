# ADR-0015 — Defer the marketplace, build the seams

**Status:** Accepted

## Context
Plugin and agent marketplaces are a headline long-term goal, but building a
discovery/review/trust/billing marketplace before there is an ecosystem or proven
contracts is classic over-engineering (Risk R5, R14). Yet retrofitting
extensibility onto a closed core is expensive and often impossible.

## Decision
**Defer the marketplace to V2**, but **build all its seams from V1**: the
`ModelProvider`/`Tool`/`Agent` contracts, the plugin **manifest** with declared
scopes, the **registry**, the **sandbox** and trust tiers, **capability tokens**,
and **cost metering** (the future billing substrate). First-party capabilities use
these exact seams, so they are battle-tested before third parties arrive. The
marketplace then adds only marketplace-specific machinery (submission/review
pipeline, signing, ratings, revocation, later monetization).

## Consequences
- **Positive:** no wasted marketplace effort before demand; contracts are proven
  by first-party use before being frozen as public API; marketplace becomes an
  addition, not a re-architecture.
- **Negative:** the discipline of using the public seams internally (even when a
  shortcut is tempting) must be maintained; some "we'll need it later" plumbing
  (manifests, capability tokens) is paid for before it visibly pays off.

## Alternatives considered
- **Build the marketplace early:** rejected — premature, no ecosystem, unproven
  contracts.
- **Closed platform, no extensibility:** rejected — abandons a core goal and the
  Ravi persona.
