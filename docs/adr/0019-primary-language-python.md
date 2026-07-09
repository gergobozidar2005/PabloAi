# ADR-0019 — Python as the primary language (typed)

**Status:** Accepted

## Context
Language choice is the highest-leverage technical decision: it determines access
to the AI/LLM/agent ecosystem, concurrency model for many in-flight I/O-bound
model calls, hireability, and long-term maintainability. The workload is
overwhelmingly I/O-bound (waiting on providers), not CPU-bound.

## Decision
Use **Python** for the agent/capability/AI plane, where the ecosystem
(LLM SDKs, RAG, embeddings, MCP, tooling) is by far the richest and iteration is
fastest, with **strict typing (type hints + a strict type checker) as a hard rule**
to recover maintainability. Keep the option open to implement a few
**latency-critical/systems components in Go** (API gateway, sandbox supervisor,
workflow scheduler) **only when a measured need appears** — the contract/service
boundaries make a targeted polyglot split cheap. **Start single-language**; do not
begin polyglot. If the founding team is JS-native, **TypeScript everywhere** is an
accepted alternative (see Consequences).

## Consequences
- **Positive:** fastest AI feature velocity, largest talent pool, best ecosystem
  fit; strict typing mitigates the classic dynamic-language maintainability risk;
  async handles I/O-bound concurrency well.
- **Negative:** GIL/CPU-bound weakness (largely irrelevant here; heavy work is
  offloaded to providers/sandboxes); requires enforced typing discipline to stay
  maintainable at scale.
- **Reversibility:** because logic sits behind contracts, individual components can
  be rewritten in another language later without a platform rewrite.

## Alternatives considered
- **TypeScript everywhere:** strong, fully defensible (unified stack, great async);
  chosen only if the team is JS-native — decision hinges on team skills (OQ-4), not
  a large technical gap.
- **Go primary:** rejected as primary — thin AI ecosystem forces reimplementation;
  reserved for latency-critical infra.
- **Rust primary:** rejected — slow to build, smallest AI ecosystem; reserved for
  sandbox/hot-path niches.
