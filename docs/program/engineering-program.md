# PabloAI — Engineering Program

**Purpose:** transform the frozen architecture (docs 01–27, ADRs 0001–0030,
[Architecture Freeze §27](../architecture/27-architecture-freeze.md)) into an
executable delivery program: GitHub milestones, project structure, epics,
dependencies, critical path, Definition of Ready/Done, and implementation order.

**Ground rules:**
- **The architecture is frozen.** Nothing in this program introduces or changes an
  architectural decision. Every epic and issue traces to a spec section or ADR.
  A work item that would touch a frozen element must follow the
  [change-approval process §27.6](../architecture/27-architecture-freeze.md#276-change-approval-process)
  — it is *not* schedulable until that trail exists.
- Milestones reuse the frozen **M0–M9** gates from
  [Roadmap §36](../architecture/10-roadmap.md#36-milestones-definition-of-done-gates).
- Implementation order follows the frozen 12-step sequence in
  [Roadmap §37](../architecture/10-roadmap.md#37-implementation-order), refined to
  epic granularity.
- The full MVP issue list is in
  [mvp-issue-breakdown.md](mvp-issue-breakdown.md).

---

## 1. GitHub Milestones

Create these ten milestones verbatim. **MVP = M0–M3.** V1 = M4–M7. V2 = M8–M9.
Only M0–M3 are populated with issues now (per the roadmap's "build for the next
quarter" principle); M4+ epics exist as placeholders and are broken down when MVP
exits.

| Milestone | Title | Exit criteria (Definition of Done gate, from §36) |
|---|---|---|
| **M0** | Foundations | Repo + CI live; the 5 contracts defined **with conformance suites**; local `docker compose` stack boots with seed data and no cloud keys |
| **M1** | Single-agent slice | One goal runs end-to-end through one agent with **streaming, tracing, and cost recorded**; synthetic probe green |
| **M2** | Routing & multi-provider | ≥3 providers (Anthropic, OpenAI, Ollama) behind the contract; policy routing + failover pass conformance **and chaos tests** |
| **M3** | Multi-agent (MVP exit) | Planner decomposes to a validated DAG; Research + Coding agents execute; agent-as-tool works within loop/budget guards; **all four invariants green** |
| M4 | Memory & RAG | Long-term memory recall + hybrid RAG with citations pass eval thresholds (§23.6) |
| M5 | Safe execution | Code & browser sandboxes + **egress broker** pass security/red-team tests; capability tokens enforced end-to-end |
| M6 | Multi-tenant & governance | Isolation tests green at scale; audit log, export/hard-delete, budgets live |
| M7 | Durable workflows | Kill-a-worker-mid-step resumes correctly (effect ledger full); scheduled workflow runs |
| M8 | Scale (cells) | Two-cell deploy with tenant routing + residency; load test at §16 targets |
| M9 | Extensibility & marketplace | Third-party plugin authored via SDK, published, installed, run sandboxed & metered |

**Invariant gates apply to every milestone** ([Overview §4](../architecture/01-overview.md#4-non-functional-requirements)):
sandboxed untrusted execution, zero cross-tenant access, every model/tool call
audited & cost-attributed, core never imports a concrete provider/tool/agent.
A milestone cannot close with an invariant red — no exceptions.

---

## 2. GitHub Projects structure

One **Project (v2)**: **“PabloAI Delivery”** — a single source of truth across
milestones (multiple projects fragment the dependency picture).

### Custom fields

| Field | Type | Values |
|---|---|---|
| `Status` | single-select | Backlog · Ready · In Progress · In Review · Blocked · Done |
| `Epic` | single-select | EP-01 … EP-15 (+V1 placeholders EP-16 … EP-23) |
| `Milestone` | milestone | M0–M9 |
| `Area` | single-select | contracts · core · agents · tools · providers · memory · knowledge · platform · api · events · prompts · evals · deploy · docs *(mirrors the monorepo layout, [§25.1](../architecture/25-developer-experience.md#251-repository-layout))* |
| `Size` | single-select | XS (≤½d) · S (1d) · M (2–3d) · L (1wk) · XL (needs split — not schedulable) |
| `Priority` | single-select | P0 (critical path) · P1 (milestone-required) · P2 (nice-to-have) |
| `Risk` | single-select | low · medium · high (high ⇒ spike first) |
| `CP` | checkbox | on the critical path (§5) |

### Views

1. **Board** — by `Status`, filtered to current milestone (daily standup view).
2. **Table by Epic** — grouped by `Epic`, sorted by dependency order (planning view).
3. **Roadmap** — items on a timeline by `Milestone` (stakeholder view).
4. **Critical Path** — filter `CP = true`, sorted by order (the "is MVP on track?" view).
5. **Blocked** — filter `Status = Blocked` (unblocking is the tech lead's first job daily).

### Automation & labels

- Item added → `Status: Backlog`; PR linked → `In Review`; PR merged → `Done`.
- Labels: `epic:EP-NN`, `area:*`, `type:feat|test|infra|docs|spike`,
  `mvp`, `invariant` (touches one of the four invariants → mandatory security review),
  `frozen-element` (touches §27.2–27.5 → change-approval process required).

---

## 3. Epics

Every epic names its **spec anchor** — the frozen source it implements. MVP epics
(EP-01–EP-15) are broken into issues; V1 epics (EP-16+) are placeholders.

| Epic | Name | Spec anchor | Milestone | Issues |
|---|---|---|---|---|
| **EP-01** | Foundations & Developer Experience | §25, §31 CI/CD | M0 | 6 |
| **EP-02** | Core Contracts & Conformance | §12, ADR-0024 | M0 | 7 |
| **EP-03** | Event Spine (bus, outbox, registry) | §19, ADR-0003/0028 | M0–M1 | 5 |
| **EP-04** | Data & Tenancy | §17, ADR-0026 | M0–M1 | 6 |
| **EP-05** | IAM & Authorization | §17–18 (doc 04), ADR-0009 | M1 | 5 |
| **EP-06** | API Gateway & Streaming | §18, ADR-0027 | M1 | 7 |
| **EP-07** | Model Providers & Router | §12.6, §28, ADR-0014 | M1–M2 | 8 |
| **EP-08** | Prompt & Context Assemblers | §20–21, ADR-0029 | M1–M2 | 6 |
| **EP-09** | Orchestrator, Session & Working Memory | §14, ADR-0022 | M1 | 6 |
| **EP-10** | Agent Runtime & First Agents | §12.8, §10 | M1–M3 | 5 |
| **EP-11** | Planning Engine | §13, ADR-0021 | M3 | 7 |
| **EP-12** | Tools, MCP & Effect Ledger (minimal) | §12.7, §15, ADR-0023 | M3 | 6 |
| **EP-13** | Cost & Metering | §24, ADR-0014 | M1–M3 | 4 |
| **EP-14** | Observability | §22 (doc 05), ADR-0013 | M1 | 5 |
| **EP-15** | Evals & Quality Gates | §23, ADR-0017 | M2–M3 | 6 |
| EP-16 | Long-term Memory & Consolidation | §13 (doc 03), ADR-0006 | M4 | V1 |
| EP-17 | Knowledge & RAG | §14 (doc 03), ADR-0007 | M4 | V1 |
| EP-18 | Sandboxes & Egress Broker | ADR-0011, §18.2 | M5 | V1 |
| EP-19 | Durable Workflows & Scheduler | ADR-0016, §15 full | M7 | V1 |
| EP-20 | Broker Extraction (NATS) & Multi-node | ADR-0003 | M7 | V1 |
| EP-21 | Plugin SDK & Registry | §26–27 (doc 06) | M9 | V2 |
| EP-22 | Operational Readiness (SLOs, DR drills) | §22 (doc 22) | M6+ | V1 |
| EP-23 | Security Completion (KMS, supply chain) | §26, ADR-0030 | M5–M6 | V1 |

**MVP total: 89 issues across 15 epics** (full breakdown in
[mvp-issue-breakdown.md](mvp-issue-breakdown.md)).

Note on the effect ledger: the *full* ledger + reconciliation belongs to M7
(EP-19), but the **minimal two-phase guard** ships in MVP (EP-12) because the Tool
conformance suite ([§12.10](../architecture/12-core-contracts.md#1210-conformance-requirements))
requires `Effectful` dedupe from day one. This mirrors the spec, not a new decision.

---

## 4. Dependency graph

```mermaid
flowchart TB
    EP01[EP-01 Foundations & DevEx] --> EP02[EP-02 Contracts & Conformance]
    EP02 --> EP03[EP-03 Event Spine]
    EP02 --> EP04[EP-04 Data & Tenancy]
    EP04 --> EP05[EP-05 IAM & AuthZ]
    EP03 --> EP09[EP-09 Orchestrator/Session/WM]
    EP04 --> EP09
    EP02 --> EP07[EP-07 Providers & Router]
    EP05 --> EP06[EP-06 API & Streaming]
    EP09 --> EP06
    EP02 --> EP08[EP-08 Prompt/Context Assemblers]
    EP07 --> EP10[EP-10 Agent Runtime & Agents]
    EP08 --> EP10
    EP09 --> EP10
    EP02 --> EP12[EP-12 Tools/MCP/Ledger-min]
    EP05 --> EP12
    EP10 --> EP11[EP-11 Planning Engine]
    EP12 --> EP11
    EP03 --> EP13[EP-13 Cost & Metering]
    EP07 --> EP13
    EP03 --> EP14[EP-14 Observability]
    EP07 --> EP15[EP-15 Evals & Gates]
    EP08 --> EP15
    EP11 --> M3exit((M3 — MVP exit))
    EP13 --> M3exit
    EP14 --> M3exit
    EP15 --> M3exit
```

Structural rules the graph encodes:
- **Nothing precedes contracts** (EP-02): every other epic implements or consumes
  them (the narrow waist, ADR-0002/0024).
- **State before features**: data/tenancy (EP-04) precedes anything that persists;
  isolation exists before user data does (Roadmap §37 rule 5).
- **Tools before Planner** (EP-12 → EP-11): the Planner plans *over* the tool/agent
  catalog (§13.3); it cannot be validated against an empty catalog.
- **Cross-cutting epics (EP-13/14/15) start early and never finish** — they attach
  acceptance criteria to every milestone rather than being a phase (Roadmap §37,
  "cross-cutting from day one").

---

## 5. Critical path

The longest dependency chain to MVP exit — slippage here slips M3 one-for-one.
Issues on it are flagged `CP` / `P0` in the project.

```
EP-01.3 local stack
  → EP-02.1 shared types (RequestContext/errors/streaming)
  → EP-02.5–6 conformance suites
  → EP-03.3 outbox  ∥  EP-04.2–3 core schema + RLS
  → EP-09.2 blackboard (OCC MemoryStore)
  → EP-07.1 first provider (Anthropic) + EP-07.4 router core
  → EP-08.1–2 prompt assembler (minimal)
  → EP-06.3–4 goal submit + SSE stream          ⇒ **M1 gate**
  → EP-07.2–3 remaining providers + EP-07.5 failover  ⇒ **M2 gate**
  → EP-10.1 agent runtime loop
  → EP-12.1–2 tool runtime + native tools
  → EP-11.1–5 plan schema → validators → DAG scheduler
  → EP-11.6–7 re-planning + termination caps    ⇒ **M3 gate / MVP exit**
```

**Watch items on the path** (from the Phase-2 validation, RES-5): the prompt
assembler (EP-08) and blackboard (EP-09.2) are *new* components with no
off-the-shelf fallback — schedule them first within their milestone and staff them
with the strongest people. **Off-path parallel lanes** (can absorb more engineers
without contention): EP-05 IAM, EP-13 cost, EP-14 observability, EP-15 evals,
EP-04.5–6 partitioning/isolation-tests.

---

## 6. Definition of Ready (DoR)

An issue may move `Backlog → Ready` only when **all** hold:

1. **Spec-anchored** — links the exact section/ADR it implements. An issue that
   cannot cite its spec is either mis-scoped or requires the freeze process (§27.6);
   both mean *not ready*.
2. **Acceptance criteria are testable** — phrased as observable behaviour
   (conformance case, integration assertion, or eval threshold), not "works".
3. **Contract impact stated** — touches a frozen element? Then labelled
   `frozen-element` and the §27.6 trail exists *before* scheduling.
4. **Test/eval impact stated** — which suites (unit/contract/integration/eval) it
   adds or must keep green.
5. **Dependencies resolved or explicitly accepted** — all `blocked-by` issues are
   Done, or the tech lead has approved parallel work behind an interface stub.
6. **Sized S–L** — XL must be split; unsized is unschedulable.
7. **Security/privacy screen** — `invariant`-labelled issues have a named security
   reviewer up front.

## 7. Definition of Done (DoD)

An issue may move to `Done` only when **all** hold
(operationalizes [§25.8](../architecture/25-developer-experience.md#258-coding-standards--contribution-guide)):

1. Acceptance criteria demonstrably met (test or recorded demo linked in the PR).
2. **Tests:** unit + affected conformance/integration suites green; coverage
   ratchet not lowered.
3. **Evals:** if AI-affecting (prompt/model/routing/retrieval), the CI eval gate
   and **cost-regression gate** pass (§23.7).
4. **Four invariants green** — the isolation, sandbox, audit/cost-attribution, and
   no-vendor-imports checks pass in CI.
5. **Observability wired** — new hot paths emit traces, metrics, cost events, and
   catalogued events (§19); no P1 data in logs (scrub test).
6. **Docs current** — contract/API/event/prompt changes update the corresponding
   spec *in the same PR* (§25.6); ADR added/superseded if a decision was made.
7. Reviewed and merged to trunk behind a feature flag if user-visible; migrations
   follow expand→migrate→contract.
8. No new cross-aggregate coupling (module-boundary lint green).

---

## 8. Implementation order (waves)

Refines the frozen 12-step order (Roadmap §37) into staffable waves. Waves overlap;
a wave *starts* when its critical-path predecessor is demo-able, not perfect.

| Wave | Content (epics) | Milestone | Exit demo |
|---|---|---|---|
| **W1** | EP-01 all · EP-02 all · EP-03.1–3 · EP-04.1–4 | **M0** | Compose stack boots; conformance suites run against a stub provider; outbox round-trips an event |
| **W2** | EP-07.1+4 · EP-08.1–2 · EP-09 all · EP-05.1–3 · EP-06 all · EP-14.1–3 · EP-13.1 | **M1** | A real goal streams end-to-end through one agent-less turn with trace + cost recorded |
| **W3** | EP-07.2–3+5–8 · EP-08.3–6 · EP-15.1–3 · EP-05.4–5 · EP-04.5–6 · EP-14.4–5 | **M2** | Kill a provider mid-stream → automatic failover; routing modes demonstrable; eval gate blocks a seeded regression |
| **W4** | EP-10 all · EP-12 all · EP-11 all · EP-13.2–4 · EP-15.4–6 | **M3** | "Research and summarize" (journey J1) runs: Planner → DAG → Research+Coding agents → tools → budget-capped, streamed, fully traced |
| W5+ | EP-16–EP-23 broken down at MVP exit | M4–M9 | Per V1/V2 roadmap |

Sequencing rationale is the frozen one (§37): contracts and the walking skeleton
first, hot path with one agent before many, router before multi-agent, tools before
Planner, persistence/tenancy before user data, cross-cutting concerns inside every
wave's DoD rather than deferred.

---

## 9. Program-level risks (delivery, not architecture)

| Risk | Mitigation in this program |
|---|---|
| Critical-path novel components (assemblers, blackboard) slip | Front-loaded in W2; `CP` view; strongest staffing; spike issues allowed before sizing |
| Conformance suites treated as "later" | They are M0 exit criteria — nothing merges a provider/tool/agent without them |
| Cross-cutting epics starved by feature pressure | DoD items 4–5 make them unskippable per-PR, not a separate backlog |
| Scope creep past MVP | Only M0–M3 populated; anything else needs a milestone re-plan, visible to all |
| Freeze erosion under deadline | `frozen-element` label + §27.6 gate; the program contains **zero** issues that modify a frozen decision |
