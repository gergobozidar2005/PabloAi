# 01 — Overview

Covers spec sections **1–6**: Executive Summary, Product Vision, Functional
Requirements, Non-Functional Requirements, User Personas, User Journeys.

---

## 1. Executive Summary

PabloAI is a **modular, multi-agent AI platform** — an "operating system for
agents." Where a conventional assistant is one model behind one prompt, PabloAI
is an orchestration layer that decomposes a user's goal into a plan, delegates
steps to specialized agents, lets those agents call tools and other agents,
and preserves memory and knowledge across sessions.

The architecture is built around five load-bearing ideas:

1. **A stable core, replaceable everything else.** The Orchestrator, Event Bus,
   and a small set of contracts (Agent, Tool, Model Provider, Memory Store) are
   the only things the whole system depends on. Providers, agents, tools, and
   storage backends are plugins behind those contracts.
2. **Everything is an event.** Agent work, tool calls, and state transitions are
   published to an event bus. This gives us observability, replay, audit, and
   loose coupling almost for free, and is the substrate for asynchronous
   multi-agent collaboration.
3. **Model-agnostic by construction.** No business logic names a provider. A
   Model Router selects a model per-call based on cost, latency, quality,
   context length, tool support, and live health.
4. **Local-first and cloud-native from the same codebase.** A single-binary /
   single-compose deployment for individuals; the identical services scale
   horizontally behind a control plane for teams.
5. **Secure and multi-tenant by default.** Every action carries an identity and
   a scoped set of permissions; all untrusted execution (code, browser, tools)
   is sandboxed; tenant isolation is enforced at the data layer.

**Recommended MVP posture:** ship a *modular monolith* (one deployable, clean
internal module boundaries) with a pluggable provider/agent/tool/memory layer,
Postgres + pgvector for state and vectors, and an in-process event bus with a
message-broker-ready interface. This delivers value in weeks while keeping every
seam we will later cut for scale. See
[ADR-0001](../adr/0001-modular-monolith-over-microservices.md).

**What this document set is:** an implementation-ready specification. A separate
engineering team should be able to build V1 from these documents and the ADRs
without re-deciding architecture. Where a decision is deliberately deferred, it
is listed in [Open Questions](11-open-questions-and-recommendations.md).

---

## 2. Product Vision

> PabloAI should eventually become a complete **AI Operating System** that
> assists users across software development, research, productivity,
> automation, and personal workflows.

### The shape of the product

- **A conversation is a session, not a request.** Users express goals in natural
  language; the system may work for seconds or hours, across many model calls,
  agents, and tools, reporting progress and asking for input when needed.
- **Agents are first-class, composable, and extensible.** The platform ships a
  roster of specialized agents (Planner, Research, Coding, Review, Testing,
  Docs, Memory, Browser, Automation, Vision, Voice, Finance, Personal
  Assistant) and lets users and third parties author new ones.
- **The platform is the moat, not any single model.** Value accrues in
  orchestration, memory, tools, and the marketplace — all of which outlive any
  individual model generation.
- **It runs where the user needs it.** A privacy-conscious individual can run it
  fully local with Ollama; a team can run it as a managed cloud service; an
  enterprise can run hybrid with sensitive data and models on-prem.

### What we are explicitly **not** building first

To avoid overengineering (a stated constraint), the initial versions deliberately
**defer**: a public plugin/agent *marketplace with billing*, fine-grained
autonomous learning/self-improvement, voice/vision as core paths, and a
bespoke workflow-designer UI. The architecture leaves clean seams for all of
these (see [Roadmap](10-roadmap.md)) but does not build the machinery early.

### Guiding product tenets

| Tenet | Implication for architecture |
|---|---|
| Goals, not commands | First-class Planner + Workflow engine, not just request/response |
| Trust through transparency | Every agent action is inspectable, attributable, and replayable |
| The user owns their data | Exportable memory/knowledge; local-first option; clear deletion |
| Extensible by outsiders | Stable public contracts + sandboxed extension runtime |
| Cost is a feature | Cost tracked per request/agent/tenant and used in routing |

---

## 3. Functional Requirements

Grouped by capability. IDs (`FR-x`) are referenced throughout the spec. Priority:
**P0** = MVP, **P1** = V1, **P2** = V2+.

### Conversation & Orchestration
- **FR-1 (P0)** Accept natural-language goals via API and UI, maintain
  multi-turn session state, and stream responses/progress.
- **FR-2 (P0)** Decompose a goal into an ordered/parallel plan of steps (Planning
  Engine) with explicit dependencies.
- **FR-3 (P0)** Delegate steps to the appropriate agent (Agent Orchestration) and
  aggregate results.
- **FR-4 (P1)** Support human-in-the-loop checkpoints (approve/reject/edit a plan
  or a tool call before execution).
- **FR-5 (P1)** Support long-running, resumable workflows that survive process
  restarts (Workflow Engine).

### Agents
- **FR-6 (P0)** Provide a stable Agent contract; ship Planner, Research, and
  Coding agents at MVP.
- **FR-7 (P1)** Ship Review, Testing, Documentation, Memory, and Browser agents.
- **FR-8 (P2)** Ship Automation, Vision, Voice, Finance, Personal Assistant agents.
- **FR-9 (P1)** Allow agent-to-agent delegation (an agent may call another agent
  as a tool).
- **FR-10 (P2)** Allow users to define custom agents (prompt + tools + model
  policy + optional code) without forking the platform.

### Models
- **FR-11 (P0)** Integrate OpenAI, Anthropic, and Ollama providers behind one
  contract; **FR-11a (P1)** Google Gemini and OpenRouter.
- **FR-12 (P0)** Route each model call by policy (cost/latency/quality/context/
  tool-support/health).
- **FR-13 (P1)** Fail over automatically to an alternate provider/model on error
  or timeout.

### Tools & Execution
- **FR-14 (P0)** Tool-calling framework with a typed tool contract and schema
  validation.
- **FR-15 (P0)** MCP (Model Context Protocol) client — consume external MCP
  servers as tool sources.
- **FR-16 (P1)** Sandboxed code execution.
- **FR-17 (P1)** Browser automation as a tool.
- **FR-18 (P1)** File management (per-tenant workspace: read/write/list/delete).
- **FR-19 (P2)** Scheduling (cron/one-shot triggers that start workflows).
- **FR-20 (P2)** Notifications (email/push/webhook) as outbound channels.

### Memory & Knowledge
- **FR-21 (P0)** Short-term (working) memory per session.
- **FR-22 (P1)** Long-term memory (durable facts/preferences/episodes) with
  recall.
- **FR-23 (P1)** Knowledge base ingestion (documents/URLs) + **RAG** retrieval.
- **FR-24 (P2)** Learn from prior interactions (feedback → memory → improved
  routing/prompting). Bounded, auditable, never silent.

### Platform
- **FR-25 (P0)** Multi-user authentication; **FR-26 (P0)** authorization
  (RBAC + per-resource scopes); **FR-27 (P0)** multi-tenant data isolation.
- **FR-28 (P0)** Observability: traces, metrics, structured logs for every
  request and agent step.
- **FR-29 (P0)** Cost tracking per request/agent/tenant.
- **FR-30 (P1)** Plugin system for tools/agents/providers.
- **FR-31 (P2)** Plugin & Agent **marketplaces** (discovery → install → run).

---

## 4. Non-Functional Requirements

Targets are stated as V1 objectives unless noted; they are **budgets**, meant to
drive design, and are revisited each phase.

| Attribute | Requirement | Notes / how we meet it |
|---|---|---|
| **Latency** | First token ≤ 1.5 s p95 (single-agent turn); orchestration overhead (our code, non-model, non-retrieval) ≤ 150 ms p95; retrieval ≤ 600 ms p95 (separate budget) | Budgets **derived and reconciled** in [16 — Capacity & Cost Model](16-capacity-and-cost-model.md#162-performance-budgets-reconciled--fixes-the-c5-contradiction); re-rank excluded from the 150 ms budget |
| **Throughput** | 1,000 concurrent sessions per cloud cell; horizontally scalable beyond | Sized in [Capacity Model §16.4](16-capacity-and-cost-model.md#164-compute-sizing-workers--services); stateless services + external state |
| **Availability** | 99.9% for the control/API plane (V1) → 99.95% (V2) | Redundant stateless services; managed HA datastores; graceful degradation |
| **Durability** | No acknowledged workflow state is ever lost | Durable event log + transactional outbox; RPO ≈ 0 for workflow state |
| **Scalability model** | Scale by tenant (cells) and by agent workload (workers) independently | Control plane vs. data plane split |
| **Security** | Deny-by-default; sandboxed untrusted execution; encrypted at rest & in transit; secrets never in logs | [Security Architecture](04-apis-and-security.md#security-architecture) |
| **Privacy** | Data residency selectable; full export & hard delete; local-only mode | [Privacy](04-apis-and-security.md#privacy-considerations) |
| **Portability** | Same core runs single-node (laptop) and multi-node (cluster) | [ADR-0001](../adr/0001-modular-monolith-over-microservices.md), [ADR-0010](../adr/0010-local-first-and-cloud-parity.md) |
| **Extensibility** | Add a provider/tool/agent without modifying core; public SemVer'd contracts | [Extensibility](06-extensibility.md) |
| **Maintainability** | Any capability replaceable behind its interface; ≥ 80% of core covered by tests | [Testing](07-reliability-and-quality.md) |
| **Observability** | 100% of requests traced end-to-end; every model call attributable to tenant+cost | [Observability](05-infrastructure.md#observability) |
| **Cost efficiency** | Per-tenant cost visible in near-real-time; routing can enforce budgets | [Cost Optimization](05-infrastructure.md#cost-optimization-strategy) |
| **Compliance readiness** | Architecture supports SOC 2 / GDPR controls (audit log, DPA, deletion) without redesign | Audit event stream, RBAC, data map |
| **Accessibility & i18n** | UI meets WCAG 2.1 AA; content pipeline is locale-agnostic | UI phase |

**Non-negotiable invariants** (violating any is a release blocker):
1. No agent or tool executes untrusted input outside a sandbox.
2. No cross-tenant data access is possible via any code path.
3. Every model call and tool call emits an auditable, cost-attributed event.
4. The core never imports a specific provider/tool/agent implementation.

---

## 5. User Personas

| Persona | Who they are | Primary goals | What they need from the architecture |
|---|---|---|---|
| **Devin — Solo Developer / Power User** | Runs PabloAI locally, privacy-conscious, wants a coding+research copilot | Automate multi-step dev tasks; keep data on-device | Local-first mode, Ollama support, low setup friction, code+browser tools |
| **Tara — Team Lead / Builder** | Adopts PabloAI for a small team; builds custom agents/workflows | Standardize workflows; share agents; control cost | Multi-user, RBAC, cost dashboards, plugin authoring, API-first |
| **Priya — Platform / Ops Engineer** | Operates PabloAI for an org | Reliability, security, cost control, upgrades | Observability, deploy story, tenant isolation, failure recovery |
| **Sam — End User (non-technical)** | Uses an assistant built on PabloAI | Get tasks done in plain language | Reliable conversation, transparency, human-in-the-loop, notifications |
| **Ravi — Third-party Extension Developer** | Publishes tools/agents to the marketplace | Reach users; safe, documented APIs | Stable public contracts, sandbox, SDK, marketplace |
| **Nora — Security / Compliance Officer** | Approves PabloAI for regulated use | Auditability, data governance | Audit log, deletion/export, data residency, least privilege |

These personas drive priorities: **Devin + Tara + Sam** are the V1 audience;
**Priya + Nora** shape the non-functional bar; **Ravi** shapes the extension
contracts we must get right early even if the marketplace ships later.

---

## 6. User Journeys

Representative end-to-end flows. Each names the components involved (defined in
[System Architecture](02-system-architecture.md)) so requirements trace to design.

### J1 — "Research and summarize" (Sam, MVP)
1. Sam: *"Compare the top 3 open-source vector databases and recommend one for a
   local-first app."*
2. **API Gateway → Orchestrator** creates a session; **Planner Agent** produces a
   plan: `search → fetch × N → synthesize → cite`.
3. **Research Agent** executes web/search **tools** (via MCP), streaming partial
   findings; **Model Router** picks a cheap-but-capable model for extraction and
   a stronger one for the final synthesis.
4. **Memory System** stores the session's working set; the final answer + sources
   are returned and optionally saved to the **Knowledge Base**.
5. Every step emitted events → visible in the trace view; cost shown to Sam.

### J2 — "Implement a feature" (Devin, local, V1)
1. Devin points PabloAI at a repo and asks for a change.
2. **Planner** → steps: `understand → edit → test → review`. **Coding Agent**
   edits files in a **sandboxed workspace**; **Testing Agent** runs the suite in
   the **code-execution sandbox**; **Review Agent** critiques the diff.
3. **Human-in-the-loop checkpoint**: Devin approves the diff before it is written
   back. Long-running run is **resumable** if the laptop sleeps.
4. All models are local (Ollama); nothing leaves the machine.

### J3 — "Recurring automation" (Tara, cloud, V2)
1. Tara defines a workflow: every weekday 08:00, gather metrics, draft a report,
   post to Slack.
2. **Scheduler** triggers the **Workflow Engine**; agents execute; **Notification**
   service delivers the result. Failures trigger **retry + alert** (see
   [Failure Recovery](07-reliability-and-quality.md#failure-recovery-strategy)).

### J4 — "Extend the platform" (Ravi, V2)
1. Ravi authors a tool against the public Tool SDK, tests it locally, and
   publishes to the **Plugin Marketplace**.
2. Tara discovers and installs it; it runs **sandboxed** with least-privilege
   scopes she grants. Cost and usage are tracked per tool.

### J5 — "Govern and audit" (Nora, V1)
1. Nora exports the full audit log for a tenant, verifies every model/tool call is
   attributed, issues a hard-delete for a user, and confirms data residency.

Each journey maps back to Functional Requirements: J1→FR-1/2/3/12/23; J2→FR-6/16/
4/5/11; J3→FR-19/5/20/13; J4→FR-30/31/16; J5→FR-27/28/24-privacy.
