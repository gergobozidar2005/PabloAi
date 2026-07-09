# 05 — Infrastructure

Covers spec sections **20–25**: Deployment, Scalability, Observability,
Monitoring, Logging, Cost Optimization.

---

## 20. Deployment Strategy

One codebase, several deployment profiles, from a laptop to a cluster. This is a
core requirement (local-first **and** cloud-native) and shapes everything: no
component may hard-depend on a cloud-only primitive without a local fallback. See
[ADR-0010](../adr/0010-local-first-and-cloud-parity.md).

### Deployment profiles

| Profile | Audience | Shape | Stores |
|---|---|---|---|
| **Local single-node** | Devin (solo, privacy) | One process (modular monolith) or one `docker compose`; in-process event bus | **Postgres+pgvector** (bundled in compose — the standard local store; keeps vector/RAG parity with cloud), local dir for blobs, Ollama for models. *(SQLite is not used: it lacks pgvector and would silently drop RAG/memory — see [ADR-0005](../adr/0005-postgres-pgvector-first-datastore.md)/[ADR-0026](../adr/0026-data-model-and-tenancy-conventions.md).)* |
| **Self-hosted server** | Small team / on-prem | Compose or a small Kubernetes install; a few replicas | Postgres, Redis, object storage, broker |
| **Managed cloud (multi-tenant)** | SaaS | Kubernetes, autoscaled stateless services + worker pools; managed datastores | Managed Postgres/pgvector, Redis, S3, broker, secrets manager |
| **Hybrid / BYO-model** | Enterprise | Control plane in cloud; sensitive data & model inference in customer VPC/on-prem | Customer-owned data stores + models |

The **same container images and configuration schema** run in every profile;
profiles differ by which implementations of the pluggable interfaces (bus, blob
store, secrets, model providers) are wired in. Config over forks.

### Packaging & rollout

- **Containers** as the unit; **Kubernetes** for cloud/self-hosted; plain
  `docker compose` for local; a single static binary is a stretch goal for the
  smallest local install.
- **Infrastructure as Code** (Terraform/Pulumi) for cloud; Helm charts for k8s.
- **Progressive delivery**: rolling/blue-green for stateless services; canary for
  risky changes; feature flags to decouple deploy from release.
- **Expand→migrate→contract** DB changes for zero-downtime deploys.
- **Config & secrets** from environment/secrets manager, never baked into images.

---

## 21. Scalability Strategy

### Scale the planes independently

- **Control plane** (Gateway, Orchestrator, Planner, Session, Workflow API): all
  **stateless** → scale horizontally behind a load balancer; state in datastores.
- **Capability plane** (Agent Runtime, Tool Runtime, Sandboxes): a **worker
  pool** consuming from queues; scale on queue depth / concurrent goals. Heavy or
  slow work (code exec, browser, big RAG) runs here so the hot path stays light.
- **Data plane**: scale each store per its own playbook (Postgres read replicas +
  partitioning; Redis cluster; object storage is elastic; broker partitions).

### Cell-based architecture for large scale

Beyond a single cluster, we scale by **cells** — self-contained deployments each
serving a subset of tenants, each with its own data stores and blast radius. A
thin global control plane routes a tenant to its cell.

```mermaid
flowchart TB
    R[Global router\ntenant → cell] --> C1
    R --> C2
    subgraph C1[Cell A · region EU]
        A1[Services] --- D1[(Stores)]
    end
    subgraph C2[Cell B · region US]
        A2[Services] --- D2[(Stores)]
    end
```

Cells give us: horizontal scale beyond one cluster, **data residency** (a cell
per region), **fault isolation** (one cell's outage ≠ global outage), and simpler
capacity planning. See [ADR-0012](../adr/0012-cell-based-scaling.md).

### Handling LLM-specific scaling realities

- **Provider rate limits & latency dominate**, not our CPU. The Model Router does
  **client-side load balancing across providers/keys**, queues, and backpressure;
  budgets and concurrency caps prevent a single tenant from starving others.
- **Statelessness of agent turns** lets any worker handle any step; long-running
  workflows persist state and can resume on any worker.
- **Caching** (prompt/response, embeddings, retrieval) blunts both cost and load.

---

## Observability

*(Spec §22 Observability, §23 Monitoring, §24 Logging — one coherent system.)*

Observability is a **non-functional invariant**: 100% of requests traced, every
model call attributable. Built on the Event Bus + OpenTelemetry so we are not
locked to a vendor. See [ADR-0013](../adr/0013-otel-observability-stack.md).

### The three pillars, plus a fourth

| Pillar | What | Implementation |
|---|---|---|
| **Traces** | End-to-end causal path of a goal across services/agents/tools/model calls | OpenTelemetry spans; `traceId` propagated from Gateway through every step and event; export to Tempo/Jaeger or a vendor |
| **Metrics** | Rates, latencies, errors, saturation (RED/USE); domain metrics (tokens, cost, cache hit, queue depth, plan size) | OTel metrics → Prometheus-compatible; dashboards in Grafana |
| **Logs** | Structured, JSON, correlated (`traceId`, `tenantId`, `goalId`), **P1-scrubbed** | Structured logging → Loki/ELK; sampling for high-volume paths |
| **Events/Audit** | The domain event stream doubles as an audit & replay log | Durable event store; immutable audit subset |

### AI-specific observability (what generic APM misses)

- **Per-step reasoning trace**: model, prompt template id (not raw secret
  content), token counts, tool calls, retrieved doc ids, cost — for every step,
  enabling full **replay** and debugging of agent behavior.
- **Quality signals**: user feedback (👍/👎, edits, rejections), eval scores,
  hallucination/faithfulness flags on RAG answers.
- **Routing decisions**: why the Router chose model X (cost/latency/health), so
  routing itself is debuggable.

### Monitoring & alerting (§23)

- **SLOs** with error budgets on the control/API plane (availability, latency,
  successful-goal rate). Alerts fire on **symptoms users feel** (SLO burn),
  not just resource metrics.
- **Golden signals** per service; **synthetic probes** for critical journeys
  (submit a canned goal end-to-end).
- **On-call runbooks** linked from alerts; every alert is actionable or it's
  deleted.
- **Cost & budget alerts** (below) are first-class monitoring, not an afterthought.

### Logging discipline (§24)

- Structured, leveled, correlated, sampled; **no P1 payloads or secrets** in
  logs by default (redaction in the logging layer, verified by tests).
- Retention per data class; audit logs retained longer and immutable.

---

## 25. Cost Optimization Strategy

For an LLM platform, **inference cost is the dominant variable cost** and a
first-class design concern (tenet "cost is a feature"). Cost tracking is a P0
requirement (FR-29).

### Measure everything, attribute precisely

- Every `model.called`/`tool.called` event carries tokens and computed cost,
  tagged with tenant/user/goal/agent → the Cost service aggregates in near-real
  time. Cost is queryable by any of those dimensions.
- **Budgets** at tenant/user/goal level; the Model Router **enforces** them
  (throttle, downgrade, or stop-and-ask when a budget is hit).

### Reduce cost without hurting quality

| Lever | How |
|---|---|
| **Right-size the model per call** | Router picks the cheapest model that meets the task's quality/context/tool needs; cheap models for extraction/classification, strong models only for hard reasoning/synthesis |
| **Prompt & response caching** | Cache identical/similar prompts; exploit provider prompt-caching; cache embeddings and retrieval results |
| **Context economy** | Retrieve top-K within a budget; summarize/compress history; trim memory to salient items — tokens are the bill |
| **Batching & de-duplication** | Batch embeddings and independent calls; dedupe concurrent identical requests |
| **Local models for suitable work** | Route eligible/PII/high-volume-cheap tasks to Ollama/local models (also a privacy win) |
| **Cap runaway agents** | Per-goal/agent token & step budgets + loop guards (see [Agent Comms](02-system-architecture.md#10-agent-communication-model)) |
| **Cheaper embeddings/re-rankers** | Route embedding/re-rank calls too; they add up at ingest scale |

### Make cost visible and actionable

- Per-tenant cost dashboards and exportable usage records (also enables
  chargeback/billing later).
- Cost regressions surfaced in CI for representative workloads (a "cost budget"
  eval), so a prompt change that doubles token use is caught before release.

See [ADR-0014](../adr/0014-cost-tracking-and-budget-enforcement.md).
