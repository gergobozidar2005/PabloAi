# ADR-0006 — Tiered memory with consolidation & decay

**Status:** Accepted

## Context
Long-term memory is a core differentiator, but a single undifferentiated memory
store grows unbounded, injects stale/irrelevant context (hurting quality and
cost), and raises privacy concerns. Different information has different lifetimes
and access patterns.

## Decision
Model memory as **explicit tiers** — working (session), episodic (decaying
summaries), semantic (durable facts/preferences), procedural (reusable task
templates) — with a lifecycle of **capture → consolidate → recall → decay**.
- A **Memory Agent** performs consolidation (summarize, extract facts, dedupe,
  link entities) on schedule and at session end.
- **Recall** ranks by semantic similarity + recency + salience within a token
  budget.
- **Decay/forgetting** down-weights and archives stale/superseded/low-salience
  memory.
- Memory is owner-scoped (user/tenant/agent), provenance-tagged, and fully
  user-inspectable/editable/deletable. Learned procedural memory is **suggested,
  not silently applied**.

## Consequences
- **Positive:** relevant, bounded context → better answers and lower cost;
  privacy-respecting; supports FR-24 learning without silent behavior change.
- **Negative:** consolidation/decay is non-trivial logic with tunable policy
  (salience thresholds, decay rates) that must be calibrated empirically (Open
  Question OQ-8); consolidation itself costs model calls (budgeted).

## Alternatives considered
- **Single flat memory store:** rejected — unbounded, noisy, privacy-hostile.
- **No long-term memory (stateless):** rejected — defeats the product vision.
- **Fully autonomous self-modification from memory:** rejected for now — unsafe
  without oversight (OQ-7).
