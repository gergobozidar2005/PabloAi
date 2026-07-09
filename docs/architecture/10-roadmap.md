# 10 — Roadmap, Milestones & Implementation Order

Covers spec sections **35–37**: Roadmap (MVP → V1 → V2 → Future), Milestones,
Implementation Order.

Phases are defined by **capability and confidence**, not calendar dates
(estimates are indicative and should be re-planned with the real team). Each
phase is shippable and delivers user value on its own.

---

## 35. Roadmap

```mermaid
flowchart LR
    MVP["MVP\nOne agent, end-to-end, real value"] --> V1["V1\nMulti-agent, memory, RAG, multi-user"]
    V1 --> V2["V2\nScale, workflows, extensibility, marketplace"]
    V2 --> FUT["Future\nAI OS: learning, voice/vision, autonomy"]
```

### MVP — "It works end-to-end" (~foundation quarter)

**Goal:** a single, honest vertical slice that proves the core loop and every
critical seam, usable by persona **Devin/Sam**.

- Core loop: Gateway → Orchestrator → **Planner** → **Agent Runtime** →
  **Model Router** → provider, with **streaming**.
- Agents: **Planner, Research, Coding** (FR-6).
- Models: **OpenAI, Anthropic, Ollama** behind the `ModelProvider` contract;
  **routing** by policy + failover (FR-11/12).
- Tools: `Tool` contract + **MCP client**; a handful of native tools (FR-14/15).
- Memory: **working memory** (FR-21).
- Platform: **auth + RBAC + single-tenant→multi-tenant-ready**, **observability
  (traces/metrics/logs)**, **cost tracking** (FR-25–29).
- Event bus: **in-process behind the interface**; transactional outbox.
- Deploy: **local single-node** (`docker compose`) is the primary target.

**Explicitly not in MVP:** long-term memory, RAG, marketplace, browser/code
sandboxing beyond a basic guarded executor, multi-cell scale.

### V1 — "A real product for teams" 

**Goal:** multi-user, memory, knowledge, safe execution — deployable as a managed
service or self-hosted; audience **Devin + Tara + Sam + Nora**.

- Agents: add **Review, Testing, Documentation, Memory, Browser** (FR-7);
  agent-as-tool delegation (FR-9).
- Memory: **long-term (episodic/semantic/procedural)** + consolidation (FR-22).
- Knowledge: **ingestion + hybrid RAG + citations + re-ranking** (FR-23).
- Execution: **sandboxed code execution + browser automation + file workspace**
  (FR-16/17/18).
- Models: add **Gemini + OpenRouter** (FR-11a); automatic **failover** hardened
  (FR-13).
- Workflows: **durable, resumable, human-in-the-loop checkpoints** (FR-4/5).
- Platform: full **multi-tenant isolation (RLS)**, **budgets/quotas**, audit log,
  export/delete (privacy), **plugin system** (FR-30), broker (**NATS**) for
  multi-node.
- Deploy: **managed cloud (k8s)** + **self-hosted**; local-first parity maintained.

### V2 — "Platform & scale"

**Goal:** an extensible platform others build on; scales horizontally; audience
adds **Priya + Ravi**.

- **Plugin & Agent marketplaces** (discover/install/version/review/sandbox)
  (FR-31); **custom user-defined agents** (FR-10).
- Scale: **cell-based architecture**, data residency, autoscaled worker pools
  ([Scalability](05-infrastructure.md#21-scalability-strategy)).
- Automation: **scheduling + notifications** productionized (FR-19/20).
- Extract hot modules into services where measured need exists
  ([ADR-0001](../adr/0001-modular-monolith-over-microservices.md)).
- Advanced RAG (query rewriting, parent-doc, early GraphRAG); model quality
  registry maturing.
- Compliance milestones (SOC 2 Type II readiness, formal DPA).

### Future — "AI Operating System"

- **Learning from interactions** at scale, bounded & auditable (FR-24):
  procedural-memory templates feeding the Planner; routing that adapts to
  measured quality.
- **Vision & Voice** agents as first-class modalities; **Finance/Automation/
  Personal Assistant** agents (FR-8).
- Marketplace **monetization**; enterprise features (SSO/SCIM, per-tenant keys,
  advanced residency); dedicated vector/graph stores where warranted.
- Deeper autonomy with strong guardrails; multi-cell federation.

---

## 36. Milestones (definition-of-done gates)

| M | Milestone | Done when… |
|---|---|---|
| **M0** | Foundations | Repo, CI, contracts (`ModelProvider`/`Tool`/`Agent`/`MemoryStore`/`EventBus`) defined with conformance test suites; local dev stack boots |
| **M1** | Single-agent slice | A goal runs end-to-end through one agent with streaming, tracing, and cost recorded |
| **M2** | Routing & multi-provider | ≥3 providers behind the contract; policy routing + failover pass conformance & chaos tests |
| **M3** | Multi-agent | Planner decomposes; Research/Coding execute; agent-as-tool works within loop/budget guards |
| **M4** | Memory & RAG | Long-term memory recall + hybrid RAG with citations pass eval thresholds |
| **M5** | Safe execution | Code & browser sandboxes pass security/red-team tests; capability tokens enforced |
| **M6** | Multi-tenant & governance | Isolation tests green; audit log, export/delete, budgets live |
| **M7** | Durable workflows | Kill-a-worker-mid-step test resumes correctly; scheduled workflow runs |
| **M8** | Scale (cells) | Two-cell deploy with tenant routing + residency; load test at target concurrency |
| **M9** | Extensibility/marketplace | Third-party plugin authored via SDK, published, installed, run sandboxed & metered |

Each milestone must keep **the four invariants** (Overview §4) green — they are
gates, not aspirations.

---

## 37. Implementation Order

Order is chosen so that **every step de-risks the next** and the **hardest seams
are proven earliest** (walking-skeleton first, breadth later).

```mermaid
flowchart TB
    A[1 · Contracts + skeleton\nModelProvider/Tool/Agent/EventBus\n+ CI + local stack] --> B[2 · Single-agent hot path\nGateway→Orchestrator→Agent→Router→provider\n+ streaming + tracing + cost]
    B --> C[3 · Model Router\nrouting policy + failover + cache]
    C --> D[4 · Tools + MCP client\ntyped tools, schema validation, scopes]
    D --> E[5 · Planner + multi-agent\ndelegation with guards]
    E --> F[6 · Persistence & tenancy\nPostgres, sessions, RBAC, RLS, working memory]
    F --> G[7 · Memory + RAG\nlong-term memory, ingestion, hybrid retrieval, evals]
    G --> H[8 · Safe execution\ncode/browser sandboxes, capability tokens]
    H --> I[9 · Durable workflows\ncheckpoints, outbox, resume, scheduler]
    I --> J[10 · Broker + multi-node\nextract bus to NATS]
    J --> K[11 · Plugin system + SDK\nregistry, versioning]
    K --> L[12 · Scale (cells) + marketplace + advanced RAG]
```

### Why this order

1. **Contracts and the walking skeleton first.** The whole architecture rests on
   the narrow-waist contracts and the event spine; build and test them before any
   feature so everything after clicks into stable seams.
2. **Prove the hot path with one agent** before adding many — validates streaming,
   tracing, and cost, which every later feature depends on.
3. **Router before multi-agent** — multi-model is a core promise and cheaper to
   get right on a simple path.
4. **Tools/MCP before Planner** — the Planner plans *over* available tools/agents;
   they must exist first.
5. **Persistence/tenancy before memory/RAG** — memory and knowledge are
   tenant-scoped; isolation must exist before storing user data.
6. **Safe execution before opening up** — no untrusted code/tools run until the
   sandbox and capability tokens are proven.
7. **Durability before scale** — resumable workflows must work on one node before
   distributing across a broker and cells.
8. **Extensibility last** — the public SDK/marketplace should freeze only after
   the contracts have been battle-tested by first-party use.

**Cross-cutting from day one (not a later phase):** observability, cost tracking,
security invariants, and tests/evals are built *into* every step above — they are
the definition of "done" for each, never a follow-up.
