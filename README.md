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
| 17 | [Data Architecture](docs/architecture/17-data-architecture.md) | Domain model, ERD, schemas, keys, tenancy/RLS, migrations, indexing, partitioning, lifecycle |
| 18 | [API Specification](docs/architecture/18-api-specification.md) | Resources, endpoints, error taxonomy→HTTP, streaming, pagination, idempotency, rate limits, compatibility |
| 19 | [Event Catalog](docs/architecture/19-event-catalog.md) | Envelope, payload schemas, correlation/causation, ordering/delivery, replay, retention, DLQ, evolution, ownership |
| 20 | [Prompt Architecture](docs/architecture/20-prompt-architecture.md) | Layered prompts, templates, versioning, composition, safety, testing, governance |
| 21 | [Context & Token Management](docs/architecture/21-context-and-token-management.md) | Context assembly, token budgets, prioritization, compression, overflow, isolation, caching |
| 22 | [Operational Readiness](docs/architecture/22-operational-readiness.md) | SLOs/SLAs, error budgets, RPO/RTO, DR, backups, alert thresholds, runbooks, incident response |
| 23 | [Evaluation Framework](docs/architecture/23-evaluation-framework.md) | Golden datasets, scoring, routing/prompt/agent evals, acceptance thresholds, CI/release gates |
| 24 | [Cost Governance](docs/architecture/24-cost-governance.md) | Budgets per scope, enforcement, alerts, forecasting, billing model, dashboards |
| 25 | [Developer Experience](docs/architecture/25-developer-experience.md) | Repo layout, local dev, config, testing/debugging/release workflows, coding standards |
| 26 | [Security Completion](docs/architecture/26-security-completion.md) | STRIDE threat model, trust boundaries, secrets, KMS/rotation, supply chain, secure SDLC |
| 27 | [Architecture Freeze & Governance](docs/architecture/27-architecture-freeze.md) | Frozen ADRs/contracts/APIs/events, breaking-change policy, change approval, evolution rules |
| — | [ADR Index](docs/adr/README.md) | Architecture Decision Records |
| — | [Engineering Program](docs/program/engineering-program.md) | Milestones, GitHub Project structure, epics, dependency graph, critical path, DoR/DoD, Solo+AI delivery profile, creation strategy |
| — | [MVP Issues (manifest)](docs/program/mvp-issues.yaml) | **Canonical machine-readable** 92-issue manifest (M0–M3) — source of truth for issue creation |
| — | [MVP Issue Breakdown](docs/program/mvp-issue-breakdown.md) | Generated human view of the manifest (never hand-edited) |
| — | [Program Validation Report](docs/program/program-validation-report.md) | Defect resolutions + machine-validation gate results (v1.1) |
| — | [`tools/program-validator.py`](tools/program-validator.py) | Delivery tooling: validates the graph, computes the critical path, regenerates the breakdown |

> **Phase 1 hardening** produced docs 12–16 + ADRs 0021–0025 (closed the six P0
> blockers). **Phase 2 completion** produced docs 17–27 + ADRs 0026–0030 (closed
> the Major backlog). Both trace to the
> [Architecture Readiness Review](docs/reviews/architecture-readiness-review-v1.md);
> see the [Phase 2 final validation](docs/reviews/phase2-final-validation.md).
> The **Engineering Program** (`docs/program/`) transforms the frozen architecture
> into the executable delivery plan — it introduces no new architecture.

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
