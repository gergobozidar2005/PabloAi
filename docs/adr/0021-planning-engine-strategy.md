# ADR-0021 — Planning engine: constrained generative planning

**Status:** Accepted — resolves Open Question OQ-6.

## Context
The Planning Engine is the platform's central control component, but its approach
was undecided (OQ-6): a pure-LLM agent loop (ReAct-style, model decides each next
action) versus fully static/deterministic workflows. Pure-LLM loops are flexible
but undebuggable, unbounded, and hard to make recoverable; static workflows are
reliable but can't handle open-ended goals. The Architecture Readiness Review made
specifying this a P0 blocker (C2).

## Decision
Adopt **constrained generative planning**: the LLM **generates** a plan as a
typed, schema-validated **DAG** ([§13.2](../architecture/13-planning-engine.md#132-plan-representation));
a **deterministic engine validates and executes** it. Planning *intelligence* is
the model's; planning *control* — validation, scheduling, retries, budgets,
re-planning, termination — is code. The model proposes a data structure; it never
drives execution directly. Re-planning is **incremental and bounded**
(`maxReplans`, progress rule, reserved budget). Full spec in
[13 — Planning Engine](../architecture/13-planning-engine.md).

## Consequences
- **Positive:** execution is legible, testable, replayable, and **provably
  terminating** (hard caps the model cannot override); resilient via bounded
  re-planning; keeps LLM flexibility for the hard part (decomposition).
- **Positive:** plans are inspectable artifacts → human-in-the-loop and audit fall
  out naturally.
- **Negative:** constraining the model to a plan schema occasionally rejects a
  valid-but-malformed plan (mitigated by bounded repair, §13.5); a rigid DAG is
  less fluid than an open ReAct loop for highly exploratory tasks (mitigated by
  re-planning and `SubPlan` steps).

## Alternatives considered
- **Pure-LLM ReAct loop:** rejected as the control model — unbounded cost,
  non-terminating without external caps, undebuggable (Review R1/R3). (We still use
  model reasoning *within* a step.)
- **Fully static workflows only:** rejected — cannot address open-ended goals; but
  retained as an option for scheduled/automation flows.
- **Hierarchical Task Network / classical planner:** rejected as primary —
  powerful but brittle on natural-language goals and heavy to author; may be
  layered in later behind the same `Plan` schema.
