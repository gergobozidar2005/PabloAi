# Architecture Decision Records (ADRs)

Covers spec section **38**.

An ADR captures a single significant architectural decision: its **context**, the
**decision**, its **consequences**, and the **alternatives** weighed. ADRs are
immutable once accepted — when a decision changes, we add a new ADR that
**supersedes** the old one, preserving the reasoning trail (see
[Technical Debt §34](../architecture/09-risks-and-technical-debt.md#34-technical-debt-strategy)).

Format follows [Michael Nygard's template](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions).

## Status legend

`Proposed` · `Accepted` · `Superseded by ADR-NNNN` · `Deprecated`

## Index

| ADR | Title | Status |
|---|---|---|
| [0001](0001-modular-monolith-over-microservices.md) | Modular monolith over microservices (initially) | Accepted |
| [0002](0002-provider-tool-agent-plugin-contracts.md) | Provider / Tool / Agent as the plugin contracts (narrow waist) | Accepted |
| [0003](0003-event-bus-as-the-integration-spine.md) | Event bus as the integration spine | Accepted |
| [0004](0004-agent-communication-model.md) | Hierarchical + blackboard agent communication | Accepted |
| [0005](0005-postgres-pgvector-first-datastore.md) | PostgreSQL + pgvector as the first datastore | Accepted |
| [0006](0006-memory-tiering-and-consolidation.md) | Tiered memory with consolidation & decay | Accepted |
| [0007](0007-rag-hybrid-retrieval.md) | Hybrid retrieval + re-ranking + citations for RAG | Accepted |
| [0008](0008-api-first-transport-strategy.md) | API-first: REST + SSE (+WS) transports | Accepted |
| [0009](0009-authz-rbac-plus-capability-tokens.md) | RBAC + capability tokens for authorization | Accepted |
| [0010](0010-local-first-and-cloud-parity.md) | Local-first and cloud-native from one codebase | Accepted |
| [0011](0011-sandboxed-untrusted-execution.md) | Sandbox all untrusted execution | Accepted |
| [0012](0012-cell-based-scaling.md) | Cell-based architecture for scale & residency | Accepted |
| [0013](0013-otel-observability-stack.md) | OpenTelemetry-based, vendor-neutral observability | Accepted |
| [0014](0014-cost-tracking-and-budget-enforcement.md) | First-class cost tracking & budget enforcement | Accepted |
| [0015](0015-marketplace-deferred-but-seams-built.md) | Defer the marketplace, build the seams | Accepted |
| [0016](0016-durable-resumable-workflows.md) | Durable, resumable, idempotent workflows | Accepted |
| [0017](0017-testing-including-ai-evals.md) | Testing includes AI eval & cost gates | Accepted |
| [0018](0018-cicd-and-progressive-delivery.md) | CI/CD with progressive delivery | Accepted |
| [0019](0019-primary-language-python.md) | Python as the primary language (typed) | Accepted |
| [0020](0020-own-orchestration-borrow-libraries.md) | Own orchestration core, borrow narrow libraries | Accepted |
| [0021](0021-planning-engine-strategy.md) | Planning engine: constrained generative planning (resolves OQ-6) | Accepted |
| [0022](0022-working-memory-consistency.md) | Working-memory consistency: single-owner keys + OCC, causal reads | Accepted |
| [0023](0023-effect-ledger-and-idempotency.md) | Effect ledger for effectively-once side effects | Accepted |
| [0024](0024-core-contract-conventions.md) | Core contract conventions (context, streaming, errors, versioning) | Accepted |
| [0025](0025-prompt-injection-posture-capability-boundary.md) | Prompt injection unsolved; capability enforcement is the boundary | Accepted |
| [0026](0026-data-model-and-tenancy-conventions.md) | Canonical data model & tenancy conventions (RLS + pooling) | Accepted |
| [0027](0027-rest-api-conventions.md) | REST API conventions, error taxonomy & compatibility | Accepted |
| [0028](0028-event-schema-and-evolution.md) | Event envelope, schema registry & evolution | Accepted |
| [0029](0029-prompts-as-versioned-assets.md) | Prompts are versioned, tested, governed assets | Accepted |
| [0030](0030-kms-and-key-management.md) | Envelope encryption, KMS & key rotation | Accepted |

## Writing a new ADR

Copy an existing file, take the next number, set status `Proposed`, and link it
here. Keep it to one decision. If it changes an existing decision, mark the old
one `Superseded by ADR-NNNN`.
