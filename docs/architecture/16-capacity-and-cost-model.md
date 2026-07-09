# 16 — Capacity & Cost Model

**Resolves review blocker C5 (P0-5).** Previous NFR targets ("1,000 concurrent
sessions/cell", "first token ≤1.5 s p95", "≤150 ms orchestration overhead") were
asserted with no workload model, no derivation, and one internal contradiction
(the 150 ms budget vs. a per-query cross-encoder re-rank). This document supplies
an explicit workload model, sizing arithmetic, performance budgets that are
**internally consistent**, and a cost model with **actual numbers**.

> All figures are **engineering estimates for sizing**, stated with their
> assumptions so they can be recomputed as real telemetry arrives. They are
> budgets and planning inputs, not guarantees. Prices use representative
> list-price orders of magnitude (2025-era) — the *method* is the deliverable;
> plug current numbers into the same formulas.

---

## 16.1 Workload assumptions (the model's inputs)

A "cell" ([ADR-0012](../adr/0012-cell-based-scaling.md)) is the sizing unit.
Reference V1 cell target:

| Symbol | Assumption | Value |
|---|---|---|
| `S` | Concurrent **active** sessions per cell | 1,000 |
| `R` | User turns per active session per minute | 2 |
| `Tt` | Mean turns→goal (some turns are multi-step goals) | 1.4 |
| `Kstep` | Mean steps per goal | 3 |
| `Cstep` | Mean model calls per step (reasoning + tool-arg calls) | 1.6 |
| `Tin` | Mean input tokens per model call (with context) | 3,500 |
| `Tout` | Mean output tokens per model call | 400 |
| `Trag` | Fraction of steps doing RAG retrieval | 0.4 |
| `Reff` | Fraction of steps with an external side effect | 0.15 |
| `Dsess` | Working-set memory per active session (blackboard+context) | ~1.5 MB |
| `Ddoc` | Mean stored doc size (original+extracted+chunks) | ~250 KB |
| `V` | Embedding dimensions | 1,024 |

**Derived request rates per cell:**
- Turns/s ≈ `S·R/60` = 1000·2/60 ≈ **33 turns/s**.
- Goals/s ≈ turns/s ÷ `Tt` ≈ **24 goals/s**.
- Steps/s ≈ goals/s·`Kstep` ≈ **71 steps/s**.
- **Model calls/s ≈ steps/s·`Cstep` ≈ 114 calls/s** per cell (the dominant load).
- Tool calls/s ≈ steps/s·(1 + a bit) ≈ **~85/s**; RAG queries/s ≈ steps/s·`Trag`
  ≈ **28/s**; effectful ops/s ≈ steps/s·`Reff` ≈ **11/s**.

These five rates drive all sizing below.

---

## 16.2 Performance budgets (reconciled — fixes the C5 contradiction)

The prior contradiction came from conflating two different budgets. We separate
them explicitly:

| Budget | Definition | Target (p95) | Notes |
|---|---|---|---|
| **Orchestration overhead** | PabloAI compute on the hot path **excluding** model inference, retrieval, and tool execution — i.e., gateway auth, routing decision, context assembly bookkeeping, event/DB writes | **≤ 150 ms** | This is *our* code only. Achievable because it is memory/DB-bound, not model-bound. |
| **Retrieval latency (RAG step)** | Hybrid search + optional re-rank, when a step does RAG | **≤ 600 ms** (no re-rank ≤ 250 ms) | **Separate budget.** Re-rank is *not* part of orchestration overhead. |
| **Model first-token** | Provider TTFT | ~300–900 ms | Provider-dependent; not our budget to set, only to route/measure. |
| **End-to-end first token (single-agent turn)** | User request → first visible token | **≤ 1.5 s p95** | = orchestration (≤150 ms) + [retrieval if any, overlapped] + model TTFT. See §16.3. |
| **Full single-step latency** | request → step done | ≤ 6 s p95 typical | Dominated by model output streaming. |

**Re-rank reconciliation:** cross-encoder re-ranking lives inside the **retrieval
budget (≤600 ms)**, runs on the worker/capability plane, and is **skipped by
default** for latency-sensitive interactive turns (used when quality > latency, or
run **concurrently** with drafting). It never counts against the 150 ms
orchestration budget. Re-rank is also cache-eligible (§16.5). This removes the
inconsistency the review flagged.

**Deadlines** (from [§12.4](12-core-contracts.md#12-4-timeout-behaviour-shared))
are consistent with these budgets: model 60 s, tool 30 s, step 300 s, goal 3600 s
are *upper bounds*, not expected latencies.

---

## 16.3 First-token budget, worked

Interactive single-agent turn, p95, with RAG:

```
gateway authN/Z + routing          ≤  60 ms   (orchestration)
context assembly + budget check     ≤  90 ms   (orchestration)   → subtotal ≤150 ms
retrieval (hybrid, no rerank)       ≤ 250 ms   (overlapped w/ prompt build where possible)
model TTFT (routed Fast model)      ~ 700 ms
--------------------------------------------------
first visible token                 ≈ 1.0–1.4 s  ✓ within 1.5 s p95
```

Without RAG the turn is comfortably < 1.1 s. With re-rank enabled (quality mode)
first-token is not the SLO that applies — a "thinking…" state is shown and the
≤1.5 s SLO is explicitly relaxed for quality-mode turns (documented per-endpoint).

---

## 16.4 Compute sizing (workers & services)

**Model-call concurrency is I/O-bound** (we wait on providers). Little's Law:
`concurrency = arrival_rate × latency`.

- In-flight model calls ≈ 114 calls/s × ~4 s mean call = **~456 concurrent
  outbound calls** per cell. These are async I/O, not threads.
- **Agent/tool worker pool:** sized by CPU work between awaits (prompt assembly,
  parsing, validation) ≈ ~15 ms CPU per model call → 114×0.015 ≈ **1.7 CPU-s/s**,
  i.e. ~2 busy cores of pure CPU; provision **8–12 worker vCPUs** per cell for
  headroom, burst, and parsing spikes. Workers are **stateless** → scale on queue
  depth (target depth < 1 s of work; scale out at sustained depth > 2 s).
- **Control plane** (gateway/orchestrator/session): stateless, ~33 turns/s of
  light work → **2–3 replicas × 2 vCPU** per cell (N+1 for HA), autoscale on RPS/
  CPU.
- **Sandbox fleet** (code/browser): 11 effectful ops/s but only a fraction are
  code/browser; assume ~3 concurrent sandbox jobs mean, p95 ~15 → pool of **~20
  ephemeral microVM/container slots** per cell, autoscaled, hard TTL. This is a
  material cost line (§16.7) and is **capped per tenant**.
- **Queue sizing:** at 71 steps/s with a 2 s drain SLO, queue depth budget ≈ 150
  in-flight step messages; broker (NATS/JetStream) partitioned by `goalId` for
  per-key ordering. Dead-letter after N nacks.

**Concurrency caps (bulkheads, per [Reliability §29](07-reliability-and-quality.md)):**
per-tenant max concurrent goals (default 50), per-goal max parallel steps (default
8), per-provider outbound cap (from rate-limit headroom). These prevent one tenant
saturating the cell.

---

## 16.5 Caching (first-order cost & latency lever)

| Cache | Hit-rate assumption | Effect |
|---|---|---|
| Prompt/response (semantic + exact) | 15–30% on repeated/system-prefixed prompts | cuts model calls & TTFT |
| Provider prompt-caching (system/tool preamble) | large-preamble reuse | cuts input-token bill materially |
| Embedding cache (by content hash) | 30–50% at steady state | cuts embed calls at ingest & query |
| Retrieval/re-rank cache (by normalized query+corpus version) | 20–40% | cuts retrieval latency & re-rank cost |

Redis-backed, tenant-namespaced. Cache effects are applied as multipliers on the
cost model (§16.7) and are why the "quality" features (re-rank, consolidation)
remain affordable.

---

## 16.6 Storage & database sizing

- **Postgres (system of record + pgvector):**
  - Hot operational rows (sessions/steps/cost/ledger): at 24 goals/s × ~30
    rows/goal ≈ 720 rows/s ≈ **62 M rows/day** — partition by day, retain hot 30 d,
    archive older (cost/audit to cheaper storage). Provision write-optimized
    primary + ≥1 read replica per cell.
  - **Vector rows (pgvector):** memory + KB embeddings. At `V`=1024 dims, ~4 KB/
    vector + index. **Capacity trigger:** pgvector HNSW comfortably serves to
    ~10–50 M vectors/cell within the 250 ms retrieval budget; **beyond ~20 M
    vectors or p95 retrieval > 400 ms → migrate to a dedicated vector DB**
    ([ADR-0005](../adr/0005-postgres-pgvector-first-datastore.md) trigger, now
    quantified). Re-embedding on model change is a planned, budgeted backfill
    ([ADR-0025 sibling / M5]).
- **Object storage:** documents + artifacts + exports. `N_docs × Ddoc`; elastic,
  cheap; lifecycle-tier old artifacts.
- **Redis:** working-set cache. `S × Dsess` ≈ 1000 × 1.5 MB ≈ **~1.5 GB** hot per
  cell + cache entries → provision **8–16 GB**; it is a cache (evictable), not a
  system of record.
- **RLS + pooling note** (review M4): use a **session-scoped `tenant_id` GUC set at
  checkout** with a **transaction-pooling-safe pattern** (set-per-transaction, or a
  connection-per-tenant-context lease), never a long-lived `SET` under PgBouncer
  transaction mode — see [ADR-0005] follow-up / DB Strategy.

---

## 16.7 Cost model (LLM is the dominant variable cost)

**Per model call** (representative list prices; substitute live prices):
`cost = Tin/1000·priceInput + Tout/1000·priceOutput`.

Worked with mixed routing (cheap models for extraction, strong for synthesis) —
**blended** ~ $2.50 / 1M input, ~ $8 / 1M output (illustrative blend):
- Per call ≈ (3500/1e6·$2.50) + (400/1e6·$8) ≈ $0.00875 + $0.0032 ≈ **$0.012/call**.
- Per goal ≈ `Kstep·Cstep` ≈ 4.8 calls × $0.012 ≈ **$0.058/goal** (model only),
  before caching. With ~25% blended cache savings ≈ **$0.043/goal**.

**Per-cell model spend (steady state):** 114 calls/s × $0.012 × 86,400 s ≈
**~$118K/day at 100% duty**. Real duty cycle is far lower (sessions aren't all
active 24/7); at a **10% effective duty** ≈ **~$12K/day/cell** model cost. *This
number is why budgets, routing-to-cheap, caching, and local-model offload are
first-class* ([ADR-0014](../adr/0014-cost-tracking-and-budget-enforcement.md)) —
it also sets the unit price the business must charge above.

**Other cost lines (relative order of magnitude per cell):**
| Line | Driver | Relative magnitude |
|---|---|---|
| LLM inference | model calls | **dominant** (see above) |
| Embeddings | ingest + 28 queries/s | low–moderate (cache-sensitive) |
| Re-rank (cross-encoder) | quality-mode retrievals | moderate — **capped/skipped by default** |
| Memory consolidation | 1 LLM summarize per closed session | moderate — batched off-peak |
| Eval suite (nightly live) | golden sets | bounded, scheduled |
| Sandbox fleet | microVM/container-seconds | moderate — **per-tenant capped** |
| Vector/DB/Redis/object | storage + IOPS | low–moderate, scales with corpus |
| Egress/infra | k8s nodes, network | moderate, mostly fixed per cell |

**Expensive architectural decisions, now quantified & mitigated:** (1) per-query
re-rank → default-off/concurrent/cached; (2) LLM memory consolidation → batched,
off-peak, only on salient sessions; (3) LLM-judge evals → nightly + sampled;
(4) microVM sandboxes → pooled, TTL'd, per-tenant capped; (5) pgvector growth →
quantified migration trigger. Each has an owner metric in Cost & Metering.

---

## 16.8 Horizontal scaling & limits

- **Within a cell:** control plane and workers scale statelessly on RPS/queue-
  depth; Postgres scales via read replicas + partitioning; the **binding
  constraint is usually provider rate limits**, handled by the Router's cross-
  provider/key load-balancing, not by our CPU.
- **Beyond a cell:** add cells ([ADR-0012](../adr/0012-cell-based-scaling.md));
  the global router shards tenants → cells; near-linear scaling, per-region
  residency.
- **Known ceilings (with triggers):** pgvector (~20 M vectors/cell → dedicated
  vector DB); single-Postgres write throughput (→ partition/shard or extract hot
  modules); Redis working set (→ cluster). All are behind interfaces so the swap
  is localized.

---

## 16.9 Internal consistency check (self-audit of the numbers)

| Claim | Consistent with | Verdict |
|---|---|---|
| ≤150 ms orchestration overhead | §16.2/§16.3 — our-code-only, DB/memory-bound | ✓ (re-rank excluded) |
| ≤1.5 s first token | §16.3 worked budget | ✓ (standard mode; relaxed in quality mode) |
| 1,000 sessions/cell | §16.4 sizing (workers/DB/Redis) supports it | ✓ with stated node sizes |
| RAG re-rank | §16.2 separate 600 ms budget, default-off/concurrent | ✓ (was the contradiction; now resolved) |
| pgvector "add later" trigger | §16.6 quantified (20 M vectors / 400 ms p95) | ✓ (was unquantified) |
| "cost is a feature" | §16.7 gives real $/goal and $/cell | ✓ (was numberless) |

The model is internally consistent and every headline NFR now traces to an
assumption and an arithmetic derivation that can be re-run against telemetry.
