# 08 — Technology Stack (Options & Trade-off Analysis)

Covers spec section **32**: Technology Stack Options with Trade-off Analysis.

This section presents options honestly and then **recommends**, because the
delivery team should not have to re-decide. Recommendations optimize for
maintainability, hiring, ecosystem, and the AI-native workload — per the stated
constraints. Language/runtime is the highest-leverage choice, so it gets the most
space.

---

## 32.1 Backend language / runtime

The dominant constraints: (a) the richest AI/LLM/agent ecosystem, (b) strong
concurrency for many in-flight I/O-bound model calls, (c) team hireability, (d)
long-term maintainability.

| Option | Strengths | Weaknesses | Fit |
|---|---|---|---|
| **Python** | By far the richest AI/LLM/agent/RAG ecosystem; fastest to build AI features; huge talent pool; async is mature enough for I/O-bound LLM work | GIL/CPU-bound weakness (mostly irrelevant — work is I/O-bound and offloaded to providers); dynamic typing risk (mitigated by type hints + strict checking) | **Recommended for the AI/capability plane** |
| **TypeScript/Node** | Excellent async I/O; one language across front+back; strong MCP/tooling momentum; good typing | Smaller (but growing) native AI ecosystem; CPU work awkward | Strong alternative, esp. if team is JS-heavy or for the API/edge tier |
| **Go** | Superb concurrency, low latency, single-binary deploys (great for local-first), operationally simple | Thin AI ecosystem → reimplement or call out for AI logic; more verbose for agent logic | **Recommended for latency-critical infra** (gateway, workflow engine, sandbox supervisor) if a polyglot split is accepted |
| **Rust** | Max performance & safety; ideal for sandboxes | Slow to build in; smallest AI ecosystem; hiring | Niche: sandbox/hot-path components only |

### Recommendation

**Python for the agent/capability/AI plane**, where ecosystem velocity matters
most, with **strict typing (type hints + a strict type checker) as a hard rule**
to buy back maintainability. Keep the option open to write a few
**latency-critical or systems components in Go** (API gateway, sandbox
supervisor, workflow scheduler) once a real need appears — the service/contract
boundaries make a targeted polyglot split cheap later. **Do not start polyglot**;
start single-language (Python) to minimize complexity, and only split when a
component's requirements clearly justify it. See
[ADR-0019](../adr/0019-primary-language-python.md).

> If the founding team is JS-native, **TypeScript everywhere** is a fully
> defensible alternative with lower context-switching cost and unified tooling;
> the architecture is language-agnostic. The decision hinges on team skills, not
> on a large technical gap.

---

## 32.2 Agent / orchestration framework

| Option | Trade-off |
|---|---|
| **Build our own thin orchestration on the raw provider SDKs** | Max control, no framework churn/lock-in, exactly our contracts; more upfront work |
| **Adopt an existing agent framework wholesale** | Fast start; but frameworks are young, opinionated, churn fast, and often fight our contracts/observability/cost model |
| **Hybrid: own the core loop & contracts; borrow libraries for narrow jobs** (structured output, schema validation, MCP client) | Our best balance |

**Recommendation:** **own the orchestration core and the three contracts;**
borrow small, stable libraries for narrow concerns (structured-output parsing,
retries, MCP client, tokenization). The orchestration loop, routing, memory, and
event model are our differentiators and must not be outsourced to a fast-moving
framework. See [ADR-0020](../adr/0020-own-orchestration-borrow-libraries.md).

---

## 32.3 Datastore

Covered in depth in [Database Strategy](03-data-memory-knowledge.md#15-database-strategy).
Summary recommendation: **PostgreSQL + pgvector** as the single primary store;
**Redis** for cache; **S3-compatible object storage** for blobs; add a dedicated
vector DB / graph store / columnar analytics store **only when a measured limit
is hit**.

| Vector option | Trade-off |
|---|---|
| **pgvector (recommended start)** | One system to run; transactional with metadata/ACLs; fine to mid-scale | 
| **Dedicated (Qdrant/Milvus/etc.)** | Better at very high scale/latency; another system to operate; add later behind the `MemoryStore`/KB interface |

---

## 32.4 Event bus / messaging

| Option | Trade-off | When |
|---|---|---|
| **In-process bus** (behind the `EventBus` interface) | Zero ops; perfect for local-first & MVP monolith | MVP |
| **NATS** (recommended broker) | Lightweight, fast, JetStream gives durability/streams; easy to run locally too | V1 multi-node |
| **Redis Streams** | Reuse Redis; simplest add | Small self-hosted |
| **Kafka** | Gold standard for high-throughput durable log & replay; heavy to operate | V2 high scale |

**Recommendation:** in-process at MVP behind the interface; **NATS/JetStream**
as the default broker; Kafka only at high scale. See
[ADR-0003](../adr/0003-event-bus-as-the-integration-spine.md).

---

## 32.5 Sandbox / code & browser execution

| Option | Isolation | Cost | Fit |
|---|---|---|---|
| **Containers (per-job)** | Moderate | Low | Default for tools/code at MVP/V1 |
| **gVisor / Kata / microVMs (Firecracker)** | Strong (kernel isolation) | Moderate | Untrusted code exec at scale (V1/V2) |
| **WASM** | Strong, lightweight, fast start | Limited runtime capabilities | Great for constrained tool plugins |
| **Browser**: Playwright in a locked-down container | — | — | Browser automation tool |

**Recommendation:** ephemeral **container-per-job** initially, hardening to
**gVisor/microVM** for untrusted code as usage grows; **WASM** for lightweight
sandboxed plugins; **Playwright-in-container** for browser. See
[ADR-0011](../adr/0011-sandboxed-untrusted-execution.md).

---

## 32.6 Frontend

| Option | Trade-off |
|---|---|
| **React + TypeScript (recommended)** | Largest ecosystem/talent; excellent streaming-UI support; component libraries | 
| **Svelte / Solid** | Leaner, fast; smaller ecosystem/talent |
| **Server-driven (HTMX etc.)** | Simple; weaker for a rich, real-time agent UI |

**Recommendation:** **React + TypeScript** with a design system, built as a pure
API client (streaming via SSE/WS). Desktop via the same web app wrapped
(Tauri/Electron; **Tauri** preferred for footprint) for the local-first profile.

---

## 32.7 Infrastructure & ops

- **Containers + Kubernetes** for cloud/self-hosted; **docker compose** for local;
  **Tauri/single binary** aspiration for the smallest local install.
- **IaC**: Terraform (or Pulumi if the team prefers real code); **Helm** for k8s.
- **Observability**: **OpenTelemetry** everywhere → Prometheus/Grafana/Tempo/Loki
  (or a managed vendor); vendor-neutral by construction.
- **Secrets**: cloud secrets manager / Vault; local keychain in local mode.
- **CI/CD**: the platform's Git host CI (e.g., GitHub Actions) with the pipeline
  in [Reliability & Quality](07-reliability-and-quality.md#cicd-recommendations).

---

## 32.8 Stack summary (the recommended default)

| Layer | Choice | ADR |
|---|---|---|
| AI/agent plane language | **Python** (strict typing) | [0019](../adr/0019-primary-language-python.md) |
| Latency-critical infra (optional, later) | Go | [0019](../adr/0019-primary-language-python.md) |
| Orchestration | **Own core**, borrow narrow libs | [0020](../adr/0020-own-orchestration-borrow-libraries.md) |
| Primary datastore | **Postgres + pgvector** | [0005](../adr/0005-postgres-pgvector-first-datastore.md) |
| Cache | Redis | — |
| Blobs | S3-compatible / local dir | — |
| Event bus | In-proc → **NATS/JetStream** | [0003](../adr/0003-event-bus-as-the-integration-spine.md) |
| Sandbox | Container → gVisor/microVM; WASM for plugins | [0011](../adr/0011-sandboxed-untrusted-execution.md) |
| Frontend | **React + TS**; Tauri desktop | — |
| Observability | **OpenTelemetry** stack | [0013](../adr/0013-otel-observability-stack.md) |
| Deploy | k8s / compose / local | [0010](../adr/0010-local-first-and-cloud-parity.md) |

**Overarching principle:** every choice sits **behind an interface**, so any of
these can be replaced without touching business logic. We commit to defaults to
move fast, not because they are permanent.
