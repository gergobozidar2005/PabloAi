# ADR-0004 — Hierarchical + blackboard agent communication

**Status:** Accepted

## Context
Free-form agent-to-agent messaging is a well-known failure mode: infinite
delegation loops, exploding token cost, non-deterministic and undebuggable
behavior. Yet the platform's value is multi-agent collaboration. We need
collaboration that is powerful but bounded and legible.

## Decision
Adopt a **hierarchical delegation** topology with a **shared blackboard**:
- The Orchestrator/Planner is the manager; agents return results upward or invoke
  another agent **as a `Tool`** (a scoped, accounted, depth-limited call) — they
  do not spontaneously message arbitrary peers.
- Agents share context via a **session-scoped blackboard (working memory)** rather
  than large peer-to-peer payloads.
- Coordination is via **typed lifecycle events**, not free-text chatter.
- Runtime guardrails (not prompts) enforce: max delegation depth, per-goal/agent
  token & $ budgets, cycle detection, per-step/goal timeouts, and full step-level
  event tracing for replay.

## Consequences
- **Positive:** bounded cost, no infinite loops, legible and replayable control
  flow, decoupled producers/consumers.
- **Positive:** agent-as-tool reuses the `Tool` contract (accounting, scoping,
  sandboxing for free).
- **Negative:** less "emergent" than an open multi-agent swarm; some naturally
  peer-to-peer patterns must be expressed hierarchically. Accepted trade for
  reliability.

## Alternatives considered
- **Open peer-to-peer / swarm messaging:** rejected — unbounded cost and
  undebuggable (Risk R1/R3).
- **Single monolithic agent:** rejected — defeats the specialized-agent vision and
  scales poorly in capability.
