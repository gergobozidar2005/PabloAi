# 02 — System Architecture

Covers spec sections **7–12**: Core Architecture, Component Diagram, Service
Responsibilities, Agent Communication Model, Event Flow, Data Flow.

---

## 7. Core Architecture

### Architectural style

PabloAI is a **layered, event-driven, plugin-based** system delivered initially
as a **modular monolith** and structured so that any module can be extracted into
a service without changing its callers. The style is chosen deliberately over
microservices-first (see [ADR-0001](../adr/0001-modular-monolith-over-microservices.md))
and over a rigid pipeline (we need dynamic, cyclic agent collaboration).

The four layers:

```mermaid
flowchart TB
    subgraph L1["1 · Interface Layer"]
        UI[Web / Desktop UI]
        SDKc[Client SDKs]
        CLI[CLI]
    end
    subgraph L2["2 · Application / Control Plane"]
        GW[API Gateway]
        ORCH[Orchestrator]
        PLAN[Planning Engine]
        WF[Workflow Engine]
        SESS[Session/Conversation Service]
    end
    subgraph L3["3 · Agent & Capability Plane"]
        AR[Agent Runtime]
        MR[Model Router]
        TOOLS[Tool Runtime + MCP]
        SBX[Sandbox / Executors]
    end
    subgraph L4["4 · Platform Services"]
        MEM[Memory System]
        KB[Knowledge Base / RAG]
        AUTH[Identity & Access]
        OBS[Observability]
        COST[Cost & Metering]
        BUS[(Event Bus)]
        STORE[(Data Stores)]
    end
    UI --> GW
    SDKc --> GW
    CLI --> GW
    GW --> ORCH
    ORCH --> PLAN --> WF
    ORCH --> SESS
    WF --> AR
    AR --> MR
    AR --> TOOLS --> SBX
    AR --> MEM
    AR --> KB
    ORCH -. events .-> BUS
    AR -. events .-> BUS
    TOOLS -. events .-> BUS
    BUS --> OBS
    BUS --> COST
    AUTH --- GW
    MEM --- STORE
    KB --- STORE
    SESS --- STORE
```

### Key structural decisions

- **Control plane vs. capability plane.** The control plane (Gateway,
  Orchestrator, Planner, Workflow, Session) is stateless and decides *what*
  should happen. The capability plane (Agent Runtime, Model Router, Tools,
  Sandboxes) does the *work* and holds no durable state itself. State lives in
  Platform Services. This split is what lets us scale workers independently and
  keep the control plane highly available.
- **The Event Bus is the spine.** Components communicate results and state
  changes via events. Direct synchronous calls are used only on the request hot
  path where latency matters (e.g., Orchestrator→Agent Runtime for an
  interactive turn); everything durable/observable flows through the bus. See
  [ADR-0003](../adr/0003-event-bus-as-the-integration-spine.md).
- **Everything behind a contract.** Providers, tools, agents, memory stores, and
  bus/broker implementations are plugins behind interfaces owned by the core.
  See [ADR-0002](../adr/0002-provider-tool-agent-plugin-contracts.md).

### The three fundamental contracts (the "narrow waist")

These interfaces are the platform's public backbone; they change rarely and only
under SemVer discipline. The signatures below are **summaries** — the full,
implementation-ready contracts (request/response types, streaming, error model,
timeout/cancellation, versioning, conformance) are specified in
[12 — Core Contracts](12-core-contracts.md)
([ADR-0024](../adr/0024-core-contract-conventions.md)).

1. **ModelProvider** — `generate(request) -> stream<token|toolcall>`,
   `capabilities() -> {context, tools, modalities, cost, latencyClass}`.
   Normalizes every provider (OpenAI/Anthropic/Gemini/OpenRouter/Ollama) to one
   shape so the Router and Agents never branch on vendor.
2. **Tool** — `schema() -> JSONSchema`, `invoke(args, ctx) -> result`,
   `scopes() -> Permission[]`. Uniform for native tools, MCP tools, code exec,
   browser, and agent-as-tool.
3. **Agent** — `handle(task, ctx) -> stream<step|result>`, declaring its model
   policy, allowed tools, and memory scope. Agents are composed of models +
   tools + prompt/policy; agent-to-agent calls go through the Tool contract.

A fourth, **MemoryStore**, and a fifth, **EventBus**, are internal but equally
stable.

---

## 8. Component Diagram

C4-style container view (see [C4 model](https://c4model.com/)):

```mermaid
flowchart LR
    subgraph Clients
        WEB[Web UI]
        CLIc[CLI]
        EXT[3rd-party via API]
    end

    subgraph Edge
        GW[API Gateway\nauthN, rate-limit, routing]
    end

    subgraph Control["Control Plane (stateless)"]
        ORCH[Orchestrator]
        PLAN[Planning Engine]
        WF[Workflow Engine\ndurable state machine]
        SESS[Session Service]
        SCHED[Scheduler]
        NOTIF[Notification Service]
    end

    subgraph Capability["Capability Plane (workers)"]
        AR[Agent Runtime]
        MR[Model Router]
        TR[Tool Runtime + MCP client]
        CODE[Code Exec Sandbox]
        BROW[Browser Sandbox]
    end

    subgraph Platform["Platform Services"]
        MEM[Memory Service]
        KB[Knowledge/RAG Service]
        IAM[Identity & Access]
        COST[Cost & Metering]
        OBS[Observability Pipeline]
        REG[Plugin/Agent Registry]
    end

    subgraph Data["Data Stores"]
        PG[(Postgres + pgvector)]
        OBJ[(Object Storage)]
        CACHE[(Redis / cache)]
        BUS[(Event Bus / Broker)]
        SEC[(Secrets Manager)]
    end

    subgraph External["External"]
        LLM[LLM Providers]
        MCP[MCP Servers]
        APIS[3rd-party APIs]
    end

    WEB & CLIc & EXT --> GW --> ORCH
    ORCH --> PLAN & WF & SESS
    SCHED --> WF
    WF --> AR
    AR --> MR --> LLM
    AR --> TR --> MCP & APIS
    TR --> CODE & BROW
    AR --> MEM & KB
    ORCH & AR & TR -. events .-> BUS
    BUS --> OBS & COST & NOTIF
    MEM & KB & SESS & WF --> PG
    KB & MEM --> OBJ
    AR & MR --> CACHE
    IAM --> SEC
    REG --> PG
```

---

## 9. Service Responsibilities

| Service | Responsibility (owns) | Explicitly does **not** | Scale unit |
|---|---|---|---|
| **API Gateway** | TLS termination, authN, rate limiting, request routing, API versioning | Business logic, orchestration | Stateless, N replicas |
| **Orchestrator** | Own a goal's lifecycle; call Planner; drive execution; assemble final response; enforce human-in-the-loop gates | Long-term persistence, tool logic | Stateless |
| **Planning Engine** | Turn a goal into a validated DAG of steps with deps; re-plan on failure/new info. Fully specified in [13 — Planning Engine](13-planning-engine.md) | Execute steps | Stateless (LLM-backed) |
| **Workflow Engine** | Durably execute plans/long-running/scheduled workflows; checkpoints; retries; resume-after-crash | Decide *what* to plan | Stateful via datastore |
| **Session/Conversation Service** | Multi-turn state, message history, working-memory window | Long-term memory | Stateless + Postgres |
| **Agent Runtime** | Load an agent; run its reasoning loop; call Model Router & Tools; emit steps | Choose the model (delegates to Router) | Worker pool |
| **Model Router** | Select provider+model per call by policy; failover; caching; enforce budgets | Contain business logic | Library/service, stateless |
| **Tool Runtime** | Validate args; dispatch to native/MCP/agent-as-tool; enforce scopes | Trust inputs | Worker pool |
| **Sandboxes (Code/Browser)** | Isolated execution of untrusted code & browser sessions | Persist anything outside workspace | Ephemeral, per-job |
| **Memory Service** | Store/recall short- & long-term memory; consolidation | Document search (that's KB) | Postgres/vector |
| **Knowledge/RAG Service** | Ingest, chunk, embed, index, retrieve documents | Conversational state | Postgres+pgvector/OBJ |
| **Identity & Access (IAM)** | Users, orgs/tenants, sessions, RBAC, tokens, secrets brokering | App logic | Stateless + Postgres |
| **Cost & Metering** | Aggregate token/tool cost per request/agent/tenant; budgets | Route (informs Router) | Event consumer |
| **Observability Pipeline** | Traces, metrics, logs ingestion & export | — | Event consumer |
| **Scheduler** | Cron/one-shot triggers → start workflows | Execute agent logic | Stateless + store |
| **Notification Service** | Outbound email/push/webhook | Inbound | Event consumer |
| **Plugin/Agent Registry** | Catalog of installed plugins/agents; versions; permissions | Run them | Postgres |

**Design rule:** a service that would need another service's private data is a
smell — communicate via the Event Bus or a public contract, never a shared table.

---

## 10. Agent Communication Model

Multi-agent collaboration is where architectures usually fail (deadlock,
ballooning cost, infinite loops). PabloAI constrains it deliberately.

### Topology: hierarchical + blackboard, not free-for-all

- **Hierarchical delegation (default).** The Orchestrator (via the Planner) is
  the "manager." Agents do not spontaneously message arbitrary peers; they either
  return results up the chain or *invoke another agent as a tool* (a scoped,
  accounted, depth-limited call). This keeps control flow legible and costs
  bounded. See [ADR-0004](../adr/0004-agent-communication-model.md).
- **Blackboard for shared context.** Agents read/write a shared, session-scoped
  **working memory** ("blackboard") rather than passing large payloads
  peer-to-peer. This decouples producers from consumers and shrinks context. Its
  concurrency, consistency, and conflict-resolution model (single-owner keys +
  OCC + typed merge) is specified in
  [14 — Working Memory Consistency](14-working-memory-consistency.md)
  ([ADR-0022](../adr/0022-working-memory-consistency.md)).
- **Events for coordination, not chat.** Agents emit typed lifecycle events
  (`step.started`, `tool.called`, `agent.delegated`, `result.produced`). Other
  components (Observability, Cost, Workflow) subscribe; agents do not "talk" in
  free text to each other.

### Guardrails (all enforced by the runtime, not by prompts)

| Risk | Guardrail |
|---|---|
| Infinite delegation loops | Max delegation depth + per-goal agent-call budget; cycle detection on the call graph |
| Runaway cost | Per-goal, per-agent token/$ budgets enforced by Router; hard stop + escalate |
| Wall-clock runaway | Per-step and per-goal timeouts; workflow-level deadline |
| Non-determinism/debuggability | Every step is an event with inputs, model, tokens, cost, output ref → full replay |
| Prompt injection via tool output | Tool results are untrusted data, tagged and boundary-marked before entering a model context (see Security) |

### A2A / interoperability

The Agent contract is designed to be compatible in spirit with emerging
agent-to-agent standards and with **MCP** for tools. Internally we use our own
typed contract; externally we can expose/consume agents over MCP or an A2A
protocol adapter without changing core. Tracked in
[Open Questions](11-open-questions-and-recommendations.md).

---

## 11. Event Flow

### Event taxonomy

Events are typed, versioned, tenant-stamped, and correlation-tagged
(`goalId`/`sessionId`/`stepId`/`traceId`). Categories:

- **Lifecycle**: `session.created`, `goal.received`, `plan.created`,
  `step.started/succeeded/failed`, `goal.completed`.
- **Capability**: `model.called`, `model.responded`, `tool.called`,
  `tool.returned`, `agent.delegated`, `memory.written`, `kb.retrieved`.
- **Governance**: `cost.recorded`, `policy.violated`, `human.checkpoint.requested/
  resolved`, `audit.*`.
- **Control**: `workflow.checkpoint`, `retry.scheduled`, `deadletter.produced`.

### Delivery semantics

- **At-least-once** delivery with **idempotent** consumers (dedupe on event id).
  Exactly-once is a fiction across process boundaries; we design consumers to be
  safe under duplicates. See [ADR-0003](../adr/0003-event-bus-as-the-integration-spine.md).
- **Transactional outbox**: state changes and their events are written in one DB
  transaction, then relayed to the broker — no lost or phantom events.
- **Ordered per key** (per `goalId`) where ordering matters; global ordering is
  not assumed.
- **Dead-letter queue** for poison events + replay tooling.

### Example: an interactive turn

```mermaid
sequenceDiagram
    participant U as User
    participant GW as Gateway
    participant O as Orchestrator
    participant P as Planner
    participant A as Agent Runtime
    participant R as Model Router
    participant T as Tool Runtime
    participant B as Event Bus

    U->>GW: goal (authenticated)
    GW->>O: goal.received
    O->>B: session.created, goal.received
    O->>P: plan(goal)
    P->>R: model.call (planning)
    R-->>P: plan (DAG)
    O->>B: plan.created
    loop each ready step
        O->>A: run(step)
        A->>B: step.started
        A->>R: model.call
        R-->>A: tokens / tool request
        opt tool needed
            A->>T: tool.call(args)
            T->>B: tool.called
            T-->>A: result
        end
        A-->>O: step result (streamed)
        A->>B: step.succeeded, model.called, cost.recorded
    end
    O-->>U: final answer (streamed)
    O->>B: goal.completed
```

---

## 12. Data Flow

### Request path (hot, synchronous)

`Client → Gateway (authN/Z, rate-limit) → Orchestrator → (Planner) → Agent
Runtime → Model Router → Provider`, with tokens streamed back along the same
path. Only components needed for the interactive response are synchronous; the
Router may consult the **prompt/response cache** and **cost budget** inline.

### Knowledge path (RAG)

```mermaid
flowchart LR
    subgraph Ingest["Ingestion (async)"]
        SRC[Doc / URL / upload] --> PARSE[Parse & clean] --> CHUNK[Chunk] --> EMB[Embed] --> IDX[(Vector + keyword index)]
    end
    subgraph Query["Retrieval (hot)"]
        Q[Agent query] --> HYB[Hybrid search\nvector + BM25] --> RANK[Re-rank] --> CTX[Assemble context\n+ citations] --> LLM[Model]
    end
    IDX --- HYB
```

Retrieval is **hybrid** (semantic + keyword) with re-ranking, returns **citations**,
and respects tenant/document ACLs at query time. See
[Data, Memory & Knowledge](03-data-memory-knowledge.md).

### Memory path

Working memory (session window) is read on every turn and written after each
step. A background **Memory Agent/consolidation job** promotes salient facts from
episodic → long-term semantic memory, deduplicating and decaying stale entries.

### State ownership & the "single writer" rule

Each datum has exactly one owning service that may write it; others read via that
service's API or via events. This prevents the classic distributed-monolith trap
where everyone writes everyone's tables. Ownership map:

| Data | Owner |
|---|---|
| Users, tenants, roles, tokens | IAM |
| Sessions, messages, working memory | Session Service |
| Long-term memory | Memory Service |
| Documents, chunks, embeddings | Knowledge Service |
| Workflow/plan state, checkpoints | Workflow Engine |
| Cost records | Cost & Metering |
| Plugins/agents catalog | Registry |
| Audit/trace/metric events | Observability |

### Data classification (drives encryption, retention, residency)

- **P0 Secrets** (API keys, tokens): secrets manager only, never in DB/logs.
- **P1 User content** (messages, files, memory, KB): encrypted at rest, tenant-
  scoped, exportable/deletable, residency-tagged.
- **P2 Operational** (traces, metrics, cost): tenant-tagged, shorter retention,
  scrubbed of P1 payloads.
- **P3 Public/catalog** (plugin metadata): low sensitivity.

See [Security & Privacy](04-apis-and-security.md) and
[Database Strategy](03-data-memory-knowledge.md#database-strategy).
