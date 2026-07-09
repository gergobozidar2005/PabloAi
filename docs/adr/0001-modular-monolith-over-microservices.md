# ADR-0001 — Modular monolith over microservices (initially)

**Status:** Accepted

## Context
PabloAI must serve a solo local user *and* a scaled multi-tenant cloud, and it
has many capabilities (orchestration, agents, memory, RAG, tools, billing). A
microservices-first design is tempting for "scalability," but it imposes network
boundaries, distributed-transaction complexity, operational overhead, and slow
iteration on a small team building a still-fluid domain. The domain boundaries
themselves are not yet proven.

## Decision
Build V1 as a **modular monolith**: one deployable with strict internal module
boundaries, where each module communicates through the core contracts and the
event bus — never through shared tables or private internals. The capability
plane (agent/tool workers) may run as a separate process pool early because its
scaling profile genuinely differs, but everything else ships as one unit until a
**measured** need justifies extraction.

## Consequences
- **Positive:** fast iteration, simple local deploy (a core requirement), one
  thing to operate, refactors are in-process (cheap) while boundaries settle.
- **Positive:** because modules already talk via contracts/events, extracting one
  into a service later is a deployment change, not a rewrite.
- **Negative:** a single process can become a bottleneck or a coupling magnet if
  discipline lapses — mitigated by enforced module boundaries, the single-writer
  rule, and no cross-module imports of internals.
- **Trigger to revisit:** a module whose scaling, deploy cadence, or fault
  isolation needs clearly diverge from the whole → extract it (tracked as debt).

## Alternatives considered
- **Microservices-first:** rejected — premature distribution cost, hard to change
  boundaries, over-engineering for the current stage (Risk R5/R6).
- **Rigid pipeline architecture:** rejected — agent collaboration is dynamic and
  cyclic, not a fixed pipeline.
