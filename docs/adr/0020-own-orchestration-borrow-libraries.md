# ADR-0020 — Own orchestration core, borrow narrow libraries

**Status:** Accepted

## Context
Many agent frameworks exist, but they are young, opinionated, churn rapidly, and
often impose their own abstractions for orchestration, memory, routing, and
observability — the very things that are PabloAI's differentiators. Adopting one
wholesale couples the core to an external release cycle and fights our contracts,
cost model, and event spine.

## Decision
**Own the orchestration core** — the reasoning loop, the `ModelProvider`/`Tool`/
`Agent` contracts, the Model Router, memory tiers, and the event model. **Borrow
small, stable libraries** for narrow, well-bounded concerns: structured-output
parsing/validation, retry/backoff, the **MCP** client, tokenization, embeddings
utilities. A borrowed library must be replaceable behind our own interface and
must not dictate our architecture.

## Consequences
- **Positive:** control over the differentiating logic; no framework lock-in or
  churn on the core; clean fit with our observability, cost, and contract model;
  we can still move fast on solved sub-problems via libraries.
- **Negative:** more upfront work than adopting a framework; we own the
  maintenance of the orchestration core. Accepted deliberately — this is the
  platform's crown jewels.

## Alternatives considered
- **Adopt an agent framework wholesale:** rejected — couples core to a fast-moving
  dependency, fights our contracts/cost/observability, lock-in risk (Risk R15).
- **Build absolutely everything in-house (incl. MCP client, parsers):** rejected —
  wasteful; these are solved, stable problems best borrowed.
