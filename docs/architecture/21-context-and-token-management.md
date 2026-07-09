# 21 — Context & Token Management

**Phase 2 / M5.** Closes readiness-review **M7** (context/token budgeting
hand-waved; "context explosion" unmitigated). Specifies context assembly,
retrieval/token budgets, prioritization, compression/summarization, overflow
handling, multi-agent isolation, caching, and cost optimization. Builds on
[Capacity §16](16-capacity-and-cost-model.md), [Working Memory §14](14-working-memory-consistency.md),
[RAG §14 Knowledge](03-data-memory-knowledge.md#14-knowledge-architecture--rag),
and [Prompt Architecture §20](20-prompt-architecture.md).

---

## 21.1 The context assembler

Every model call's context is built by a deterministic **Context Assembler** (not
ad-hoc concatenation) that enforces a **token budget** and a **priority order**.
Given a model's `contextTokens` ([§12.6](12-core-contracts.md#126-contract-1-modelprovider)),
it allocates a budget and fills it by priority, compressing or dropping the lowest
priority when the budget is tight. This is what makes "context explosion"
structurally impossible — there is always a hard token ceiling per call.

```idl
struct ContextBudget {
  modelContext:   int    // model max
  reserveOutput:  int    // reserved for the response (maxTokens)
  reserveSystem:  int    // system+policy layers (never compressed)
  workingBudget:  int    // = modelContext - reserveOutput - reserveSystem
}
```

---

## 21.2 Priority order (what survives when space is tight)

Context is filled highest-priority first; the budget is consumed top-down:

| Priority | Content | Compressible? |
|---|---|---|
| 1 | System + agent + policy/safety layers ([§20.2](20-prompt-architecture.md#202-prompt-layers-trust-ordered)) | **No** (reserved) |
| 2 | Current task instructions + required inputs (`FromStep` bindings) | No |
| 3 | Immediate conversation turns (last K) | Summarize if needed |
| 4 | Retrieved knowledge (RAG top-K, post-rank) | Trim K, then drop |
| 5 | Recalled long-term memory (salient) | Trim by salience, then drop |
| 6 | Older conversation history | Summarize → drop |

Rule: **never drop priority 1–2**; if they don't fit, the request is
mis-specified → fail fast with `RESOURCE_EXHAUSTED` rather than silently truncating
instructions.

---

## 21.3 Retrieval & token budgets (concrete)

- **Retrieval budget:** RAG returns top-K within a **token sub-budget** (default
  ~25% of `workingBudget`), not "as much as retrieved." Re-rank (when enabled)
  operates within the retrieval latency budget (≤600 ms,
  [§16.2](16-capacity-and-cost-model.md#162-performance-budgets-reconciled--fixes-the-c5-contradiction)).
- **Memory budget:** long-term recall capped (default ~15% of `workingBudget`),
  filled by salience×recency×similarity.
- **History budget:** recent turns verbatim up to a cap; older turns as a rolling
  summary (§21.4).
- Budgets are **policy-configurable per agent/tenant**; the assembler enforces them
  and emits the actual token allocation for observability/cost.

---

## 21.4 Compression & summarization

- **Rolling conversation summary:** once history exceeds its budget, older turns
  are replaced by a maintained summary (a cheap-model call, cached, updated
  incrementally). Keeps long sessions bounded.
- **Retrieved-chunk compression:** optional extractive compression of long chunks
  (keep the query-relevant spans) before packing — a cheap model or heuristic,
  cached by `(chunk, query_hash)`.
- **Memory consolidation** (durable) is separate and batched
  ([§13 memory](03-data-memory-knowledge.md#13-memory-architecture),
  [ADR-0006](../adr/0006-memory-tiering-and-consolidation.md)); the assembler only
  *reads* consolidated memory.
- Summarization is itself a routed model call ([§28](06-extensibility.md#28-model-routing-strategy)),
  budgeted and cost-tracked (it is a real cost line, [§16.7](16-capacity-and-cost-model.md#167-cost-model-llm-is-the-dominant-variable-cost)).

---

## 21.5 Overflow handling

When even after compression content exceeds the budget:
1. Drop lowest-priority (6 → 5 → 4) until it fits.
2. If priority 1–2 still overflow → `RESOURCE_EXHAUSTED` (fail fast; the step is
   mis-scoped — re-plan into smaller steps, [§13.6](13-planning-engine.md#136-partial-failure-handling--re-planning)).
3. For genuinely large tasks, the Planner decomposes into **sub-steps** (map-
   reduce over chunks), each within budget — the architectural answer to "too big
   for one context."
Overflow decisions are logged so prompts/plans that chronically overflow are
tunable.

---

## 21.6 Multi-agent context isolation

- Each agent gets a **freshly assembled context** scoped to its task and
  `memoryScope` ([§12.8](12-core-contracts.md#128-contract-3-agent--memorystore-eventbus),
  [§14.10](14-working-memory-consistency.md#1410-agent-isolation)) — agents do
  **not** share raw context windows.
- Inter-agent hand-off passes **structured outputs / blackboard references**, not
  whole contexts — bounding token growth across delegation (the multi-agent
  context-explosion guard) and preserving the hierarchical model
  ([§10](02-system-architecture.md#10-agent-communication-model)).
- A sub-agent (agent-as-tool) receives a **child context**, never the parent's full
  window — depth-bounded ([§13.8 caps](13-planning-engine.md#138-termination-conditions)).
- Untrusted content stays trust-tagged across assembly so it is never promoted into
  another agent's system layer.

---

## 21.7 Context caching

- **Prompt-prefix caching:** stable high-trust layers (system/agent/policy) are
  cache-keyed so providers' prompt-caching and our own cache cut repeated input
  tokens ([§16.5](16-capacity-and-cost-model.md#165-caching-first-order-cost--latency-lever)).
- **Retrieval cache:** `(normalized query, corpus version)` → results/re-rank,
  reused across turns.
- **Summary cache:** rolling summaries and chunk compressions cached by content
  hash.
- **Embedding cache:** by content hash (ingest + query).
Caches are Redis-backed, tenant-namespaced, and invalidated on corpus/version
change.

---

## 21.8 Cost optimization (context is the bill)

Tokens are the dominant cost ([§16.7](16-capacity-and-cost-model.md#167-cost-model-llm-is-the-dominant-variable-cost)),
so context discipline is cost discipline:
- Tight budgets + priority dropping keep input tokens minimal.
- Prefix caching + summary/embedding caches cut repeated tokens.
- Cheap models for summarization/compression; strong models only for the final
  reasoning ([§28 routing](06-extensibility.md#28-model-routing-strategy)).
- The assembler emits the **actual token breakdown per call** → feeds cost
  attribution ([§24](24-cost-governance.md)) and the cost-regression CI gate.
