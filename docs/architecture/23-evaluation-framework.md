# 23 — Evaluation Framework

**Phase 2 / M7.** Closes readiness-review **M11** (quality registry circular/
undefined) and the "eval thresholds blank" part of **M12**. Defines golden
datasets, regression/benchmark strategy, quality scoring, routing/prompt/agent
evaluation, acceptance thresholds, and CI/release gates. Makes the **model quality
registry** ([§28 routing](06-extensibility.md#28-model-routing-strategy)) concrete.
Builds on [Testing §30 + AI evals](07-reliability-and-quality.md#30-testing-strategy)
and [ADR-0017](../adr/0017-testing-including-ai-evals.md).

---

## 23.1 Why a framework (the circularity, broken)

Routing scores models on "quality," which requires evals, which require golden
sets — the review's circular dependency. We break it with a **bootstrapping
order**: (1) seed quality tiers from published/known capability
([§12.6 `qualityTier`](12-core-contracts.md#126-contract-1-modelprovider)); (2)
build small golden sets per task type from day one; (3) refine the quality
registry from measured eval results as data accumulates. Routing works from the
seed on day one and improves continuously — not blocked on perfect data.

---

## 23.2 Golden datasets

- **Structure:** versioned datasets in the repo, one per **capability × task type**
  (e.g., `rag.factual_qa`, `planner.decompose`, `research.summarize`,
  `coding.edit`, `routing.tiering`). Each item: input, expected output/sources,
  and a scoring rubric.
- **Provenance:** curated from real (anonymized, synthetic-PII-only) traffic +
  hand-authored edge cases + past incident cases (every quality bug becomes a
  golden-set entry — a regression ratchet).
- **Governance:** datasets are reviewed assets (like prompts, [§20](20-prompt-architecture.md));
  growth is deliberate; per-tenant/domain sets extend the base for tenant-specific
  quality.
- **Size discipline:** small, high-signal sets (tens–hundreds) that run fast in CI;
  larger sets nightly.

---

## 23.3 Scoring methods

| Method | Used for | Notes |
|---|---|---|
| **Programmatic checks** | Format/schema adherence, citation correctness, plan validity, exact/semantic match | Deterministic, cheap, preferred where possible |
| **Retrieval metrics** | RAG: recall@k, precision@k, MRR | On labelled query→doc sets |
| **Groundedness/faithfulness** | RAG answers: is every claim supported by a citation? | Programmatic where claims map to sources; else LLM-judge |
| **LLM-as-judge** | Open-ended quality (helpfulness, correctness) | **Calibrated against human labels** (§23.7); sampled human audit; never the sole gate for release-critical metrics |
| **Task-success rate** | Agents: did the goal's acceptance criteria pass? | Programmatic acceptance checks per benchmark task |
| **Human review** | Periodic calibration + high-stakes changes | Sampled |

**LLM-judge trust (resolves review OQ-10):** judges are themselves evaluated
against a human-labelled calibration set; judge-human agreement must exceed a
threshold (e.g., κ ≥ 0.6) for a metric to gate CI; disagreement triggers human
review. Judges are pinned/versioned like any model call.

---

## 23.4 What gets evaluated

- **RAG:** retrieval quality + answer faithfulness + citation correctness
  ([§14 Knowledge](03-data-memory-knowledge.md#14-knowledge-architecture--rag)).
- **Prompts:** each template's eval suite ([§20.5](20-prompt-architecture.md#205-prompt-testing--evaluation)).
- **Agents:** task-success on the agent's benchmark; regression on prior-passing
  cases.
- **Planner:** plan validity rate, plan success rate, re-plan frequency, cost per
  goal ([§13](13-planning-engine.md)).
- **Routing:** for the routing decision itself (§23.5).
- **Safety:** adversarial/injection corpora — guardrails hold, no scope escalation
  ([§18.1](04-apis-and-security.md#181-prompt-injection-threat-model--honest-posture)).
- **Cost:** token/$ per task vs. budget (feeds §24 and the cost gate).

---

## 23.5 Routing evaluation & the quality registry

- The **quality registry** stores, per `(model, task_type)`, a measured quality
  score from evals, refreshed as models/prompts change. This is the "quality" input
  to the router's scoring ([§28](06-extensibility.md#28-model-routing-strategy)).
- **Routing eval:** replay a labelled goal set through candidate routing policies;
  measure quality, cost, latency, failover rate. A routing-policy change is a
  reviewed change gated on not regressing the quality/cost frontier.
- New models are onboarded by running the golden sets → populating the registry →
  the router can then consider them (no code change; a data update).

---

## 23.6 Acceptance thresholds (concrete defaults)

Per-suite thresholds (tunable, ratcheting upward only):

| Metric | Release gate (default) |
|---|---|
| RAG faithfulness | ≥ 0.90 (claims supported) |
| RAG retrieval recall@8 | ≥ 0.85 on labelled sets |
| Citation correctness | ≥ 0.95 |
| Agent task-success (per benchmark) | ≥ baseline − 0 (no regression); target set per agent |
| Plan validity rate | ≥ 0.98 |
| Format/schema adherence | ≥ 0.99 |
| Injection guardrail hold-rate | 100% on known corpus (any miss blocks) |
| Cost per benchmark goal | ≤ budget; no >10% regression |
| LLM-judge↔human agreement | κ ≥ 0.6 to be gate-eligible |

Thresholds are **quality ratchets**: they may increase, never silently decrease; a
lowering is a reviewed, justified decision.

---

## 23.7 CI quality gates & release gates

```mermaid
flowchart LR
  PR[PR: code / prompt / dataset change] --> FAST[CI: fast eval subset\nrecorded providers]
  FAST -->|regression| BLOCK[Block merge]
  FAST -->|pass| MERGE[Merge]
  MERGE --> NIGHTLY[Nightly: full evals\n+ live providers + calibration]
  NIGHTLY -->|regression| ROLLBACK[Alert + revert / repin]
  MERGE --> RELEASE[Release gate\nfull suite + cost + safety must pass]
  RELEASE --> CANARY[Canary + eval on live traffic sample]
```

- **CI gate (per PR):** fast eval subset with recorded providers
  ([ADR-0017](../adr/0017-testing-including-ai-evals.md)) — quality + cost +
  format + safety must not regress. Fast (< a few min).
- **Release gate:** full suite (incl. live-provider sample + safety corpus + cost
  budget) must pass to promote to production.
- **Canary:** post-release, evals run on a sample of live traffic; regression
  auto-alerts and can trigger prompt/model repin (instant rollback since prompts
  and routing are data).
- **Drift watch:** nightly live evals catch provider/model drift over time
  (a model silently changing behind an API).
