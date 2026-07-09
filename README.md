# PabloAI

> A modular, AI-native operating system for intelligent agents.

PabloAI is not a single chatbot. It is a platform that coordinates specialized
AI agents which collaborate to understand complex goals, plan multi-step
workflows, delegate work, use tools, and maintain long-term memory — across
multiple LLM providers, running locally, in the cloud, or hybrid.

This repository currently contains the **Foundation Architecture** — the
complete engineering specification that a delivery team can implement against
without having to make major architectural decisions on its own.

> **Status:** Architecture / design phase. No application code yet. This is
> intentional — the spec is the deliverable for this phase.

---

## Start here

| If you are… | Read this |
|---|---|
| An executive / stakeholder | [Executive Summary & Vision](docs/architecture/01-overview.md) |
| An engineer joining the project | [System Architecture](docs/architecture/02-system-architecture.md) then the [Tech Stack](docs/architecture/08-technology-stack.md) |
| A platform / infra engineer | [Infrastructure](docs/architecture/05-infrastructure.md) |
| A security reviewer | [APIs, AuthN/AuthZ & Security](docs/architecture/04-apis-and-security.md) |
| A PM / delivery lead | [Roadmap & Milestones](docs/architecture/10-roadmap.md) |
| Anyone wanting the "why" behind a decision | [Architecture Decision Records](docs/adr/README.md) |

## Full document map

| # | Document | Covers (spec sections) |
|---|---|---|
| 01 | [Overview](docs/architecture/01-overview.md) | Executive Summary, Product Vision, Functional & Non-Functional Requirements, Personas, User Journeys |
| 02 | [System Architecture](docs/architecture/02-system-architecture.md) | Core Architecture, Component Diagram, Service Responsibilities, Agent Communication, Event & Data Flow |
| 03 | [Data, Memory & Knowledge](docs/architecture/03-data-memory-knowledge.md) | Memory Architecture, Knowledge Architecture, RAG, Database Strategy |
| 04 | [APIs & Security](docs/architecture/04-apis-and-security.md) | API Strategy, AuthN/AuthZ, Security Architecture, Privacy |
| 05 | [Infrastructure](docs/architecture/05-infrastructure.md) | Deployment, Scalability, Observability, Monitoring, Logging, Cost Optimization |
| 06 | [Extensibility](docs/architecture/06-extensibility.md) | Plugin Architecture, Extension System, Model Routing, Marketplaces |
| 07 | [Reliability & Quality](docs/architecture/07-reliability-and-quality.md) | Failure Recovery, Testing Strategy, CI/CD |
| 08 | [Technology Stack](docs/architecture/08-technology-stack.md) | Stack Options with Trade-off Analysis |
| 09 | [Risks & Technical Debt](docs/architecture/09-risks-and-technical-debt.md) | Risks & Mitigations, Technical Debt Strategy |
| 10 | [Roadmap](docs/architecture/10-roadmap.md) | Roadmap (MVP→V1→V2→Future), Milestones, Implementation Order |
| 11 | [Open Questions & Recommendations](docs/architecture/11-open-questions-and-recommendations.md) | Open Questions, Final Recommendations |
| 12 | [Core Contracts](docs/architecture/12-core-contracts.md) | Implementation-ready interfaces, types, streaming, errors, timeouts, cancellation, versioning, conformance |
| 13 | [Planning Engine](docs/architecture/13-planning-engine.md) | Plan/DAG representation, validation, repair, re-planning, execution lifecycle, termination |
| 14 | [Working Memory Consistency](docs/architecture/14-working-memory-consistency.md) | Blackboard ownership, concurrency (OCC), conflict resolution, recovery, isolation |
| 15 | [Side-Effects & Idempotency](docs/architecture/15-side-effects-idempotency.md) | Effect ledger, replay protection, per-domain effect semantics, crash recovery |
| 16 | [Capacity & Cost Model](docs/architecture/16-capacity-and-cost-model.md) | Workload model, sizing, performance budgets, cost model with numbers |
| — | [ADR Index](docs/adr/README.md) | Architecture Decision Records |

> **Docs 12–16** and **ADRs 0021–0025** were produced by the **Architecture
> Hardening Sprint** that closed the six P0 blockers from the
> [Architecture Readiness Review](docs/reviews/architecture-readiness-review-v1.md).

## Reading conventions

- Diagrams use [Mermaid](https://mermaid.js.org/) and render natively on GitHub.
- Normative language follows [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119)
  (**MUST**, **SHOULD**, **MAY**).
- Every significant decision is captured as an [ADR](docs/adr/README.md) and
  cross-referenced from the relevant section.

## Design principles (the lens for every decision here)

1. **Modular & replaceable** — every capability is a component behind an
   interface; no component is load-bearing by accident.
2. **Secure by default** — least privilege, sandboxed execution, deny-by-default.
3. **Local-first capable, cloud-native ready** — the same core runs on a laptop
   or a cluster.
4. **API-first** — every capability is available programmatically before it has a UI.
5. **Maintainability over cleverness** — we optimise for the team of 2028, not the demo of today.
6. **Design for 5–10 years, build for the next quarter** — anticipate the future
   in the seams (interfaces, events), not in premature machinery.
