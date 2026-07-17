# PabloAI — MVP Issue Breakdown (M0–M3)

> **GENERATED FILE — do not edit by hand.**
> Canonical source of truth: [`mvp-issues.yaml`](mvp-issues.yaml).
> Regenerate with `python3 tools/program-validator.py gen-md`;
> validate with `python3 tools/program-validator.py validate`.

Companion to the [Engineering Program](engineering-program.md). **93 issues across
15 epics** for milestones M0–M3. Format per issue:

> **EP-NN.K — Title** `[Size] [Milestone] [CP?]`
> Spec: anchor · Deps: blockers
> **AC:** testable acceptance criteria

Sizes: XS ≤½d · S 1d · M 2–3d · L 1wk (L requires a session plan under the
Solo + AI profile; XL is banned by the validator). `CP` = computed critical
path (union of maximum-weight chains into each milestone-exit node). Every
issue inherits the global
[DoR/DoD](engineering-program.md#7-definition-of-ready-dor).

---

## EP-01 — Foundations & Developer Experience (M0)

**EP-01.1 — Scaffold monorepo layout with module-boundary lint** `[S] [M0] [CP]`
Spec: docs/architecture/25-developer-experience.md#251-repository-layout
Deps: none
**AC:**
- Directory tree matches section 25.1.
- Lint fails CI on a cross-module import of internals (only /contracts and public module APIs are importable); a demo violation is blocked.

**EP-01.2 — Typed config schema with fail-fast startup validation** `[S] [M0]`
Spec: docs/architecture/25-developer-experience.md#253-environment-configuration
Deps: EP-01.1
**AC:**
- A missing or invalid key aborts startup with a precise error naming the key.
- Local profile boots with documented defaults and zero cloud keys.

**EP-01.3 — Local compose stack — infrastructure bring-up** `[M] [M0]`
Spec: docs/architecture/25-developer-experience.md#252-local-development · docs/adr/0010-local-first-and-cloud-parity.md
Deps: EP-01.1
**AC:**
- compose up starts Postgres with the pgvector extension available (verified via pg_isready plus a psql extension query).
- Redis answers PING; the blob directory or MinIO is mounted and writable.
- Ollama answers a direct API smoke test (curl /api/tags lists at least one pulled model) with no application code involved.
- Zero cloud keys required; documented one-command teardown/reset.

**EP-01.4 — CI pipeline v0 (lint, typecheck, unit, secret-scan, SAST, SBOM)** `[M] [M0]`
Spec: docs/architecture/07-reliability-and-quality.md#cicd-recommendations-31 · docs/architecture/26-security-completion.md#267-secure-sdlc
Deps: EP-01.1
**AC:**
- All fast gates run per PR in under 15 minutes.
- A seeded secret and a seeded lint error each block merge.
- SBOM artifact attached to every build.

**EP-01.5 — Seed script (dev tenant, user, API key, sample data)** `[S] [M0]`
Spec: docs/architecture/25-developer-experience.md#252-local-development
Deps: EP-04.2
**AC:**
- One command produces a usable dev tenant with credentials printed once.
- Idempotent on re-run (no duplicates, no errors).

**EP-01.6 — CONTRIBUTING, PR template, CODEOWNERS with freeze pointers** `[S] [M0]`
Spec: docs/architecture/25-developer-experience.md#258-coding-standards--contribution-guide · docs/architecture/27-architecture-freeze.md#276-change-approval-process
Deps: none
**AC:**
- PR template includes DoR/DoD checklists and the frozen-element question.
- CODEOWNERS routes /contracts and /docs to architecture owners.

---

## EP-02 — Core Contracts & Conformance (M0)

**EP-02.1 — Shared contract types (Id, RequestContext, CancelToken, ErrorInfo, StreamEvent, Cost)** `[M] [M0] [CP]`
Spec: docs/architecture/12-core-contracts.md#121-notation--shared-conventions · docs/adr/0024-core-contract-conventions.md
Deps: EP-01.1
**AC:**
- All shared types implemented field-for-field per sections 12.1-12.5.
- Serialization follows wire rules (name-based fields, string enums); unknown-field tolerance verified by test.
- ErrorCode set complete with correct retryable defaults.

**EP-02.2 — ModelProvider interface plus Generate/Embed types** `[S] [M0] [CP]`
Spec: docs/architecture/12-core-contracts.md#126-contract-1--modelprovider
Deps: EP-02.1
**AC:**
- Interface and types match section 12.6 field-for-field.
- A stub provider implements the interface and streams a canned response.

**EP-02.3 — Tool interface plus ToolSpec and SideEffectClass** `[S] [M0] [CP]`
Spec: docs/architecture/12-core-contracts.md#127-contract-2--tool
Deps: EP-02.1
**AC:**
- Interface and types match section 12.7; SideEffectClass enum complete.
- A stub tool implements the interface with schema-validated args.

**EP-02.4 — Agent, MemoryStore and EventBus interfaces** `[S] [M0] [CP]`
Spec: docs/architecture/12-core-contracts.md#128-contract-3--agent---memorystore-eventbus
Deps: EP-02.1
**AC:**
- Three interfaces and their types match section 12.8.
- Stubs implement each interface.

**EP-02.5 — Cross-contract conformance suite (obligations 1-7)** `[L] [M0] [CP]`
Spec: docs/architecture/12-core-contracts.md#1210-conformance-requirements
Deps: EP-02.2, EP-02.3, EP-02.4
**AC:**
- All stubs pass the suite; a seeded violation of each obligation fails.
- Suite is packaged for reuse by any implementation (providers, tools, agents, stores).

**EP-02.6 — Per-contract conformance suites (provider, tool, agent, memory, bus)** `[L] [M0] [CP]`
Spec: docs/architecture/12-core-contracts.md#1210-conformance-requirements
Deps: EP-02.5
**AC:**
- Each suite runs in CI as a reusable kit against the stubs.
- Registry records which contract versions an implementation passed against.

**EP-02.7 — Contract SemVer plus capability-negotiation loader** `[M] [M0]`
Spec: docs/architecture/12-core-contracts.md#129-versioning-strategy--compatibility-guarantees
Deps: EP-02.2, EP-02.3, EP-02.4
**AC:**
- An implementation declaring an out-of-range contract version is rejected at load with a clear error.
- The registry records passed-against versions.

---

## EP-03 — Event Spine (M0–M1)

**EP-03.1 — Event envelope plus schema registry v0 with CI compatibility check** `[M] [M0]`
Spec: docs/architecture/19-event-catalog.md#191-envelope-every-event · docs/adr/0028-event-schema-and-evolution.md
Deps: EP-02.1
**AC:**
- Envelope fields match section 19.1 exactly.
- CI fails a PR that breaks an existing event schema or emits an unowned type.

**EP-03.2 — In-process EventBus implementation** `[M] [M0]`
Spec: docs/adr/0003-event-bus-as-the-integration-spine.md · docs/architecture/12-core-contracts.md#1210-conformance-requirements
Deps: EP-02.4, EP-03.1
**AC:**
- Passes the bus conformance suite (at-least-once, per-key order, dedupe-observable, DLQ after 5 nacks).

**EP-03.3 — Transactional outbox: table, write helper, relay** `[M] [M0]`
Spec: docs/architecture/19-event-catalog.md#196-delivery-guarantees · docs/architecture/17-data-architecture.md#173-core-schema-specification-ddl
Deps: EP-04.2, EP-03.1
**AC:**
- Crash-injection test between state write and publish shows no lost and no phantom events.
- Relay marks published_at; replays are dedupe-safe.

**EP-03.4 — MVP event catalog (lifecycle, capability, governance subset)** `[M] [M1]`
Spec: docs/architecture/19-event-catalog.md#193-catalog-payload-schemas
Deps: EP-03.1
**AC:**
- Every listed event type has a registered schema and exactly one registered publisher.

**EP-03.5 — Dead-letter queue plus basic replay tool** `[S] [M1]`
Spec: docs/architecture/19-event-catalog.md#198-retention--dead-letter
Deps: EP-03.2
**AC:**
- A poison event lands in DLQ with reason after 5 nacks and fires deadletter.produced.
- Replay re-injects by id/correlation; replay never re-executes side effects.

---

## EP-04 — Data & Tenancy (M0–M1)

**EP-04.1 — Migration framework plus expand-migrate-contract convention** `[S] [M0]`
Spec: docs/architecture/17-data-architecture.md#1711-migration-strategy
Deps: EP-01.3
**AC:**
- Migrations run idempotently on deploy; CI applies them to a fresh DB.
- Convention documented in /migrations README.

**EP-04.2 — Core schema migrations (tenant through budget per section 17.3)** `[M] [M0]`
Spec: docs/architecture/17-data-architecture.md#173-core-schema-specification-ddl · docs/adr/0026-data-model-and-tenancy-conventions.md
Deps: EP-04.1
**AC:**
- All listed tables exist and match the section 17.3 DDL (types, keys, constraints).
- Prefixed ULID generation implemented for every table PK.

**EP-04.3 — Row-level security plus SET LOCAL tenant pattern** `[M] [M0]`
Spec: docs/architecture/17-data-architecture.md#174-multi-tenancy-strategy-closes-review-m4--rls--pooling
Deps: EP-04.2
**AC:**
- App role cannot bypass RLS.
- Cross-tenant probe fails closed under PgBouncer transaction pooling.
- A session-level SET is rejected by lint/review checklist.

**EP-04.4 — Repository layer with tenant-scope guard** `[M] [M0]`
Spec: docs/architecture/17-data-architecture.md#174-multi-tenancy-strategy-closes-review-m4--rls--pooling
Deps: EP-04.3
**AC:**
- Any query without tenant scope throws before reaching the DB.
- Unit coverage on guard paths.

**EP-04.5 — Partitioning plus partition-maintenance job (outbox, cost, audit)** `[S] [M1]`
Spec: docs/architecture/17-data-architecture.md#176-partitioning-strategy
Deps: EP-04.2
**AC:**
- Partitions pre-created N days ahead; retention drop works on a synthetic 3-day dataset.

**EP-04.6 — Tenant-isolation integration test pack** `[M] [M1]`
Spec: docs/architecture/17-data-architecture.md#174-multi-tenancy-strategy-closes-review-m4--rls--pooling · docs/architecture/01-overview.md#4-non-functional-requirements
Deps: EP-04.3, EP-04.4
**AC:**
- Suite asserts isolation across API, repository, cache namespaces and event stream.
- Runs in CI as a release gate.

---

## EP-05 — IAM & Authorization (M1–M3)

**EP-05.1 — Tenant/user provisioning plus hashed scoped API keys** `[M] [M1]`
Spec: docs/architecture/04-apis-and-security.md#17-authentication--authorization
Deps: EP-04.2
**AC:**
- Create/disable tenant and user works end to end.
- API keys are hashed at rest, scoped, revocable; raw key shown once.

**EP-05.2 — JWT issuance/validation, session records, revocation** `[M] [M1]`
Spec: docs/architecture/04-apis-and-security.md#17-authentication--authorization
Deps: EP-05.1
**AC:**
- Revocation invalidates within one request.
- Token claims match the frozen spec (tenant, subject, scopes, expiry).

**EP-05.3 — RBAC roles plus deny-by-default scope checks at gateway** `[M] [M1]`
Spec: docs/architecture/04-apis-and-security.md#17-authentication--authorization · docs/adr/0009-authz-rbac-plus-capability-tokens.md
Deps: EP-05.2, EP-06.2
**AC:**
- All four roles enforced; missing scope yields 403 PERMISSION_DENIED.
- Negative tests cover every MVP endpoint.

**EP-05.4 — Capability-token library (mint/verify primitives)** `[M] [M3]`
Spec: docs/adr/0009-authz-rbac-plus-capability-tokens.md · docs/architecture/12-core-contracts.md#121-notation--shared-conventions
Deps: EP-05.2
**AC:**
- Mint produces short-lived tokens carrying exactly the requested scopes.
- Verify rejects expired, tampered, or scope-mismatched tokens.
- Library has no dependency on the tool runtime.

**EP-05.5 — Embedded policy engine plus authz decision audit** `[M] [M3]`
Spec: docs/architecture/04-apis-and-security.md#17-authentication--authorization
Deps: EP-05.3
**AC:**
- Policy decisions centralized (no scattered conditionals — enforced by review checklist).
- Every allow/deny emits an audit event.

**EP-05.6 — End-to-end capability enforcement plus adversarial test** `[M] [M3]`
Spec: docs/adr/0009-authz-rbac-plus-capability-tokens.md · docs/adr/0025-prompt-injection-posture-capability-boundary.md
Deps: EP-05.4, EP-12.1
**AC:**
- A tool call without the required capability fails CAPABILITY_MISSING regardless of prompt content (adversarial corpus subset).
- Tokens are minted per step and verified at dispatch on every tool call.

---

## EP-06 — API Gateway & Streaming (M1)

**EP-06.1 — OpenAPI v0 for the MVP surface (source of truth)** `[M] [M1]`
Spec: docs/architecture/18-api-specification.md · docs/adr/0027-rest-api-conventions.md
Deps: EP-02.1
**AC:**
- MVP endpoints specified per section 18.3 subset.
- SDK stubs generate cleanly; CI diff-check wired.

**EP-06.2 — Gateway: routing, authN, healthz/readyz, RFC 9457 errors** `[M] [M1]`
Spec: docs/architecture/18-api-specification.md#187-error-taxonomy--http-closes-review-m2-error-gap
Deps: EP-05.2
**AC:**
- /v1/healthz and /v1/readyz report app and dependency health.
- Every error path returns a problem document with the section 18.7 ErrorCode-to-HTTP mapping.
- Leak-scan test on error messages passes.

**EP-06.3 — POST /v1/goals async-first plus Idempotency-Key dedupe** `[M] [M1] [CP]`
Spec: docs/architecture/18-api-specification.md#189-idempotency-wire--effect-ledger
Deps: EP-06.2, EP-09.5
**AC:**
- Returns 202 with goal handle and stream URL immediately.
- Same key returns the same response within 24h; same key with different body yields 409.

**EP-06.4 — SSE /v1/goals/{id}/events with resume and heartbeats** `[M] [M1] [CP]`
Spec: docs/architecture/18-api-specification.md#188-streaming-endpoints-sse
Deps: EP-06.3, EP-03.2
**AC:**
- Streams token, step, tool, cost, checkpoint and done events.
- Last-Event-ID replays without gaps; heartbeat within 10s; terminal event exactly once.

**EP-06.5 — Session/message CRUD plus cursor pagination** `[S] [M1]`
Spec: docs/architecture/18-api-specification.md#185-pagination-filtering-sorting
Deps: EP-04.4
**AC:**
- Cursor pagination is stable under concurrent inserts.
- Soft-deleted rows excluded by default; max limit enforced.

**EP-06.6 — Rate limiting v0 plus headers** `[S] [M1]`
Spec: docs/architecture/18-api-specification.md#1810-rate-limiting--quotas
Deps: EP-06.2
**AC:**
- Per-key token bucket enforced with RateLimit-* headers present.
- 429 responses carry the distinguishing ErrorCode.

**EP-06.7 — Cancel endpoint plus cooperative cancellation propagation** `[S] [M1]`
Spec: docs/architecture/18-api-specification.md#183-resources--endpoints · docs/architecture/12-core-contracts.md#125-cancellation-behaviour-shared
Deps: EP-06.3, EP-09.5
**AC:**
- Cancel reaches an in-flight model call in under 1 second.
- Goal terminates CANCELLED with a terminal SSE event.

---

## EP-07 — Model Providers & Router (M1–M2)

**EP-07.1 — Anthropic provider adapter** `[M] [M1] [CP]`
Spec: docs/architecture/12-core-contracts.md#126-contract-1--modelprovider
Deps: EP-02.6
**AC:**
- Passes the full provider conformance suite.
- Streaming, tool-call events and token/cost accounting verified against recorded traffic.

**EP-07.2 — OpenAI provider adapter** `[M] [M2]`
Spec: docs/architecture/12-core-contracts.md#126-contract-1--modelprovider
Deps: EP-02.6
**AC:**
- Passes the full provider conformance suite with record/replay fixtures.

**EP-07.3 — Ollama (local) provider adapter** `[M] [M2]`
Spec: docs/architecture/12-core-contracts.md#126-contract-1--modelprovider · docs/adr/0010-local-first-and-cloud-parity.md
Deps: EP-02.6, EP-01.3
**AC:**
- Passes the full provider conformance suite running fully offline in the compose stack.
- local_only routing constraint is satisfiable end to end.

**EP-07.4 — Router core: filter, score, select plus routing modes** `[L] [M1] [CP]`
Spec: docs/architecture/06-extensibility.md#28-model-routing-strategy
Deps: EP-07.1
**AC:**
- Filtering and weighted scoring behave per section 28 on a test capability matrix.
- All four routing modes function; routed_reason emitted per call.

**EP-07.5 — Failover, circuit breakers, retry budgets** `[M] [M2]`
Spec: docs/architecture/07-reliability-and-quality.md#29-failure-recovery-strategy · docs/architecture/12-core-contracts.md#124-timeout-behaviour-shared
Deps: EP-07.4, EP-07.2, EP-07.3
**AC:**
- Chaos test killing/rate-limiting a provider mid-stream triggers automatic failover.
- Breaker opens after threshold and half-opens; retries never exceed deadline or retry budget.

**EP-07.6 — Budget enforcement hook (BudgetHandle) in the router** `[M] [M2]`
Spec: docs/architecture/24-cost-governance.md#243-enforcement-by-the-model-router · docs/adr/0014-cost-tracking-and-budget-enforcement.md
Deps: EP-07.4, EP-13.2
**AC:**
- A call exceeding remaining budget triggers the configured action.
- Block pauses and escalates — never a silent drop or overspend.

**EP-07.7 — Prompt/response plus embedding cache v0** `[M] [M2]`
Spec: docs/architecture/16-capacity-and-cost-model.md#165-caching-first-order-cost--latency-lever
Deps: EP-07.4
**AC:**
- Cache hit skips the provider call; tenant namespaces verified isolated.
- Measurable token savings on a repeated-prompt benchmark.

**EP-07.8 — model.called telemetry (tokens, cost, latency, routed_reason)** `[S] [M1]`
Spec: docs/architecture/19-event-catalog.md#193-catalog-payload-schemas
Deps: EP-07.4, EP-03.4
**AC:**
- Every model call emits model.called validated against the registry schema.

---

## EP-08 — Prompt & Context Assemblers (M1–M2)

**EP-08.1 — PromptTemplate registry (SemVer, repo-stored)** `[M] [M1]`
Spec: docs/architecture/20-prompt-architecture.md#203-templates--composition · docs/adr/0029-prompts-as-versioned-assets.md
Deps: EP-02.1
**AC:**
- Templates load with SemVer pinning from /prompts.
- model.called metadata carries promptTemplateId@version.
- Repin works without redeploy.

**EP-08.2 — Prompt assembler: layer order, trust fencing, variable validation** `[M] [M1]`
Spec: docs/architecture/20-prompt-architecture.md#202-prompt-layers-trust-ordered
Deps: EP-08.1
**AC:**
- Layers assemble in trust order; untrusted content is fenced and provenance-labelled.
- A variable failing VarSpec validation rejects assembly.
- Assembly is reproducible given template version, variables and context snapshot.

**EP-08.3 — Context assembler: budgets, priority fill, overflow** `[L] [M2] [CP]`
Spec: docs/architecture/21-context-and-token-management.md#211-the-context-assembler
Deps: EP-08.2, EP-09.2
**AC:**
- Hard token ceiling always enforced; priority order per section 21.2.
- Priority 1-2 overflow yields RESOURCE_EXHAUSTED, never silent truncation.
- Token breakdown emitted per call.

**EP-08.4 — Rolling summary plus prefix/summary caches v0** `[M] [M2]`
Spec: docs/architecture/21-context-and-token-management.md#214-compression--summarization
Deps: EP-08.3
**AC:**
- History over budget is replaced by an incrementally updated summary.
- Prefix cache reduces repeat input tokens on a benchmark.

**EP-08.5 — Assembly test pack plus telemetry** `[S] [M2]`
Spec: docs/architecture/20-prompt-architecture.md#205-prompt-testing--evaluation · docs/architecture/21-context-and-token-management.md#218-cost-optimization-context-is-the-bill
Deps: EP-08.2, EP-08.3
**AC:**
- Layer/fence/budget correctness tests pass.
- Injection-corpus fence hold-rate is reported as telemetry.

**EP-08.6 — MVP templates: planner.decompose, research, coding (plus eval stubs)** `[M] [M2]`
Spec: docs/architecture/20-prompt-architecture.md#204-versioning--lifecycle · docs/architecture/13-planning-engine.md#133-planning-pipeline
Deps: EP-08.1, EP-15.2
**AC:**
- Three reviewed templates exist with evalSuiteId wired.
- planner.decompose emits Plan JSON conforming to the section 13.2 schema on the golden set.

---

## EP-09 — Orchestrator, Session & Working Memory (M1)

**EP-09.1 — Session service plus message persistence and working window** `[M] [M1]`
Spec: docs/architecture/02-system-architecture.md#9-service-responsibilities
Deps: EP-04.4
**AC:**
- Multi-turn session state persists across requests.
- Working window retrievable per turn.

**EP-09.2 — Blackboard MemoryStore: namespaces, OCC, watch** `[L] [M1] [CP]`
Spec: docs/architecture/14-working-memory-consistency.md#141-model-single-owner-keys-on-a-versioned-namespaced-store · docs/adr/0022-working-memory-consistency.md
Deps: EP-04.2, EP-02.6
**AC:**
- Passes memory conformance vectors 1-2, 5-6 and 8 of section 14.11 (ownership, CAS, read-your-writes, monotonic reads, ordered watch, confinement).

**EP-09.3 — Merge policies plus memory.conflict escalation** `[M] [M1]`
Spec: docs/architecture/14-working-memory-consistency.md#144-conflict-resolution-typed-deterministic
Deps: EP-09.2
**AC:**
- Policies behave per spec including commutativity under reordered concurrent writes (vectors 3-4).
- A factual-key conflict emits memory.conflict instead of clobbering.

**EP-09.4 — Fenced TTL leases** `[S] [M1]`
Spec: docs/architecture/14-working-memory-consistency.md#145-locking-strategy-the-escape-hatch
Deps: EP-09.2
**AC:**
- A write with a stale fence token is rejected (vector 7).
- A crashed holder cannot wedge a key past TTL.

**EP-09.5 — Orchestrator goal lifecycle v0 (accept, dispatch to agent, stream)** `[M] [M1] [CP]`
Spec: docs/architecture/02-system-architecture.md#9-service-responsibilities · docs/architecture/13-planning-engine.md#137-execution-lifecycle
Deps: EP-09.1, EP-10.1
**AC:**
- A submitted goal is dispatched to the agent runtime and its AgentEvent stream is relayed with lifecycle events at every transition.
- Cancel and deadline honored end to end.

**EP-09.6 — Working-memory recovery test (crash mid-step)** `[M] [M1]`
Spec: docs/architecture/14-working-memory-consistency.md#149-recovery-after-failure
Deps: EP-09.2, EP-03.3
**AC:**
- Kill mid-write: step/* keys are fully committed or absent, never partial.
- goal/* CAS is unaffected by the crash.

---

## EP-10 — Agent Runtime & First Agents (M1–M3)

**EP-10.1 — Agent runtime core (minimal single-agent execution)** `[M] [M1] [CP]`
Spec: docs/architecture/12-core-contracts.md#128-contract-3--agent---memorystore-eventbus · docs/architecture/10-roadmap.md#36-milestones-definition-of-done-gates
Deps: EP-07.4, EP-08.2, EP-09.2
**AC:**
- Runs an Agent implementation against the contract with a streamed AgentEvent sequence and exactly one terminal event.
- Deadline, cancel and budget from RequestContext are enforced.

**EP-10.2 — Assistant agent v0 (real Agent for the M1 slice)** `[S] [M1]`
Spec: docs/architecture/12-core-contracts.md#128-contract-3--agent---memorystore-eventbus · docs/architecture/10-roadmap.md#36-milestones-definition-of-done-gates
Deps: EP-10.1
**AC:**
- A goal submitted via POST /v1/goals streams a real answer produced by this agent through the runtime, router and provider.
- Passes basic agent conformance (descriptor validity, event shape, memoryScope).

**EP-10.3 — Agent runtime: tool-calling loop plus delegation events** `[M] [M3] [CP]`
Spec: docs/architecture/12-core-contracts.md#128-contract-3--agent---memorystore-eventbus · docs/architecture/02-system-architecture.md#10-agent-communication-model
Deps: EP-10.1, EP-12.1, EP-08.3
**AC:**
- A model tool-call request round-trips through the tool runtime and back into context.
- Delegation events are emitted and depth-limited.

**EP-10.4 — Research agent v0** `[M] [M3]`
Spec: docs/architecture/01-overview.md#3-functional-requirements · docs/architecture/01-overview.md#6-user-journeys
Deps: EP-10.3, EP-12.2
**AC:**
- Completes the J1 benchmark set (search, fetch, synthesize with sources) within budget.
- Passes agent conformance.

**EP-10.5 — Coding agent v0 (workspace read/edit plus guarded exec)** `[L] [M3]`
Spec: docs/architecture/01-overview.md#3-functional-requirements · docs/adr/0011-sandboxed-untrusted-execution.md
Deps: EP-10.3, EP-12.2
**AC:**
- Edits files only inside the per-goal workspace (path-jail test).
- Guarded executor enforces CPU/mem/time limits and no network by default; red-team escape test passes.

**EP-10.6 — Agent conformance in CI (allowedTools, depth, memoryScope)** `[M] [M3]`
Spec: docs/architecture/12-core-contracts.md#1210-conformance-requirements
Deps: EP-10.3
**AC:**
- Unlisted tool call yields PERMISSION_DENIED; over-depth delegation yields POLICY_VIOLATION; out-of-scope memory access fails.

**EP-10.7 — Worker pool plus queue consumption and concurrency caps** `[M] [M2] [CP]`
Spec: docs/architecture/16-capacity-and-cost-model.md#164-compute-sizing-workers--services
Deps: EP-10.1, EP-03.2
**AC:**
- Caps enforced under load; scale-out on queue depth demonstrated locally.

---

## EP-11 — Planning Engine (M3)

**EP-11.1 — Plan/Step/Edge schema plus persistence** `[M] [M3]`
Spec: docs/architecture/13-planning-engine.md#132-plan-representation · docs/architecture/17-data-architecture.md#173-core-schema-specification-ddl
Deps: EP-04.2
**AC:**
- Plan JSON Schema published in the registry, matching section 13.2 field-for-field.
- Plan versions persist per goal with history retained.

**EP-11.2 — Plan generation via structured output plus capability catalog** `[M] [M3]`
Spec: docs/architecture/13-planning-engine.md#133-planning-pipeline
Deps: EP-11.1, EP-08.6, EP-12.1
**AC:**
- Planner receives only catalogued agents/tools and cannot reference others.
- Non-conforming model output routes to the BAD_PROVIDER_OUTPUT path.

**EP-11.3 — Validators: structural plus six semantic checks** `[M] [M3]`
Spec: docs/architecture/13-planning-engine.md#134-validation
Deps: EP-11.1
**AC:**
- Each of the six semantic checks rejects its seeded invalid plan with the named error.

**EP-11.4 — Repair: deterministic pass plus bounded generative pass** `[M] [M3]`
Spec: docs/architecture/13-planning-engine.md#135-repair
Deps: EP-11.3
**AC:**
- Droppable defects fixed without a model call.
- Generative repair capped at 2 attempts; exhaustion escalates PLAN_UNRESOLVABLE.

**EP-11.5 — DAG scheduler: ready-set execution, parallelism, per-step guards** `[L] [M3] [CP]`
Spec: docs/architecture/13-planning-engine.md#137-execution-lifecycle
Deps: EP-11.3, EP-10.3, EP-10.7
**AC:**
- Ready steps run in parallel within caps; step retries honor maxAttempts plus backoff inside the step timeout.
- Every transition checkpointed via the outbox and emitted as an event.

**EP-11.6 — Bounded incremental re-planning** `[M] [M3] [CP]`
Spec: docs/architecture/13-planning-engine.md#136-partial-failure-handling--re-planning
Deps: EP-11.5
**AC:**
- Succeeded steps are never re-executed.
- maxReplans=3 with the progress rule enforced; reserve exhaustion escalates instead of overrunning.

**EP-11.7 — Termination caps plus human escalation path** `[M] [M3] [CP]`
Spec: docs/architecture/13-planning-engine.md#138-termination-conditions · docs/architecture/18-api-specification.md#188-streaming-endpoints-sse
Deps: EP-11.5, EP-06.4
**AC:**
- Each cap independently halts a runaway-goal test.
- Escalation surfaces over SSE; checkpoint timeout transitions the goal to Failed.

---

## EP-12 — Tools, MCP & Effect Ledger (minimal) (M3)

**EP-12.1 — Tool runtime: schema validation plus scope check pre-dispatch** `[M] [M3]`
Spec: docs/architecture/12-core-contracts.md#127-contract-2--tool
Deps: EP-02.6, EP-05.4, EP-12.7
**AC:**
- Invalid args never reach the tool (SCHEMA_VALIDATION_FAILED).
- Missing capability yields CAPABILITY_MISSING before dispatch.
- Results are tagged Untrusted and events are emitted.

**EP-12.2 — Native tools: web_search, http_fetch, workspace file I/O** `[M] [M3]`
Spec: docs/architecture/12-core-contracts.md#127-contract-2--tool · docs/architecture/15-side-effects-idempotency.md#157-per-domain-execution-semantics
Deps: EP-12.1
**AC:**
- Each tool declares its correct SideEffectClass and passes tool conformance.
- File writes are atomic and idempotent under retry.

**EP-12.3 — MCP client to Tool adapter** `[M] [M3]`
Spec: docs/architecture/12-core-contracts.md#127-contract-2--tool · docs/architecture/01-overview.md#3-functional-requirements
Deps: EP-12.1
**AC:**
- An external MCP server's tools appear as Tool implementations passing conformance.
- MCP output is boundary-tagged untrusted.

**EP-12.4 — Effect ledger minimal: two-phase guard for Effectful** `[M] [M3]`
Spec: docs/architecture/15-side-effects-idempotency.md#154-the-effect-ledger · docs/adr/0023-effect-ledger-and-idempotency.md
Deps: EP-04.2, EP-12.1
**AC:**
- Unique-insert Intended guard wins races (concurrent duplicate attempt reads and skips).
- Committed lookup returns the stored result without re-invoking.
- Kill-between-phases test yields exactly one external effect or an escalation.

**EP-12.5 — Agent-as-tool wrapper with depth/budget guards** `[M] [M3]`
Spec: docs/architecture/12-core-contracts.md#127-contract-2--tool · docs/architecture/02-system-architecture.md#10-agent-communication-model
Deps: EP-12.1, EP-10.1
**AC:**
- An agent invoked as a tool inherits child context and scope.
- Depth and budget enforced; cycle detection trips POLICY_VIOLATION.

**EP-12.6 — Double-invoke dedupe conformance test** `[S] [M3]`
Spec: docs/architecture/15-side-effects-idempotency.md#1510-conformance-requirements-effects
Deps: EP-12.4
**AC:**
- Same-key double invoke performs no second external effect and returns the first outcome.

**EP-12.7 — Isolate delivery tooling from the /tools product module** `[S] [M3]`
Spec: docs/architecture/25-developer-experience.md#251-repository-layout · docs/architecture/12-core-contracts.md#127-contract-2--tool
Deps: EP-01.1
**AC:**
- Delivery/development tooling no longer shares the product Tool import surface: relocated outside /tools, or isolated in a bounded subpackage that product code cannot import (enforced by the module-boundary checker).
- All documented invocation paths (tools/README.md, docs/program/*, tools/README workflow, CI references) are updated and every documented command works from the new location.
- No delivery-only dependency (PyYAML) is importable from the product /tools package surface; the validator, its self-tests, and the boundary checker all pass from the new layout.
- The dual-role notes in tools/__init__.py and tools/README.md are replaced by single-role documentation.

---

## EP-13 — Cost & Metering (M1–M3)

**EP-13.1 — cost.recorded consumer to cost_record plus rollups** `[M] [M1]`
Spec: docs/architecture/24-cost-governance.md#241-measurement-the-substrate
Deps: EP-03.2, EP-04.2
**AC:**
- Every model/tool call lands in cost_record with full tags within seconds.
- Rollups by tenant, goal, agent and day are queryable.

**EP-13.2 — Budget CRUD plus scope/action model** `[M] [M2]`
Spec: docs/architecture/24-cost-governance.md#242-budgets-at-every-scope
Deps: EP-13.1
**AC:**
- Budgets configurable at all four scopes with the three actions.
- budget.exceeded emitted on breach.

**EP-13.3 — GET /v1/cost plus per-goal cost view** `[S] [M3]`
Spec: docs/architecture/24-cost-governance.md#247-dashboards
Deps: EP-13.1, EP-06.1
**AC:**
- Cost queryable by tenant, user, goal, agent and time range.
- A completed goal shows per-step cost breakdown.

**EP-13.4 — Cost-spike alert rule** `[S] [M3]`
Spec: docs/architecture/22-operational-readiness.md#225-monitoring--alert-thresholds-concrete · docs/architecture/24-cost-governance.md#244-alerts
Deps: EP-13.1, EP-14.3
**AC:**
- Synthetic spike fires a P2 alert in the local alerting path.

---

## EP-14 — Observability (M1–M2)

**EP-14.1 — OTel tracing end-to-end (gateway to provider)** `[M] [M1]`
Spec: docs/architecture/05-infrastructure.md#observability · docs/adr/0013-otel-observability-stack.md
Deps: EP-06.2
**AC:**
- One trace_id spans a full goal end to end.
- Trace joins to the event stream via the section 19.4 correlation keys.

**EP-14.2 — Structured logging plus P1 scrubbing verified by test** `[M] [M1]`
Spec: docs/architecture/05-infrastructure.md#observability
Deps: EP-01.1
**AC:**
- A seeded secret or P1 payload never reaches the log sink (scrub test in CI).
- Logs carry trace, tenant and goal correlation fields.

**EP-14.3 — Metrics plus dashboards v0 (RED plus tokens/cost/cache/queue)** `[M] [M1]`
Spec: docs/architecture/05-infrastructure.md#observability · docs/architecture/16-capacity-and-cost-model.md#162-performance-budgets-reconciled--fixes-the-c5-contradiction
Deps: EP-14.1
**AC:**
- RED and domain metrics (tokens, cost, cache, queue depth) exported.
- Dashboard shows first-token p95 and orchestration-overhead p95 against their budgets.

**EP-14.4 — Synthetic probe (canned goal, per minute)** `[S] [M2] [CP]`
Spec: docs/architecture/22-operational-readiness.md#225-monitoring--alert-thresholds-concrete
Deps: EP-06.3, EP-06.4
**AC:**
- Probe runs per minute, alerts on failure, feeds the availability SLO.

**EP-14.5 — AI-step telemetry (promptTemplateId, tokens, routed_reason)** `[S] [M2]`
Spec: docs/architecture/20-prompt-architecture.md#206-governance · docs/architecture/05-infrastructure.md#observability
Deps: EP-08.1, EP-07.8
**AC:**
- Replay of a recorded goal reproduces the step sequence from telemetry alone.

---

## EP-15 — Evals & Quality Gates (M2–M3)

**EP-15.1 — Record/replay provider harness** `[M] [M2]`
Spec: docs/adr/0017-testing-including-ai-evals.md · docs/architecture/23-evaluation-framework.md#237-ci-quality-gates--release-gates
Deps: EP-07.1
**AC:**
- All suites run against recordings deterministically at zero provider cost.
- A flag switches to live; recording refresh documented.

**EP-15.2 — Golden sets v0 (planner validity, routing tiering, agent task-success)** `[M] [M2]`
Spec: docs/architecture/23-evaluation-framework.md#232-golden-datasets
Deps: EP-15.1
**AC:**
- Three datasets in /evals with rubrics; per-PR run under 5 minutes.

**EP-15.3 — CI eval gate with section 23.6 thresholds** `[M] [M2]`
Spec: docs/architecture/23-evaluation-framework.md#236-acceptance-thresholds-concrete-defaults
Deps: EP-15.2
**AC:**
- A seeded quality regression (broken planner prompt) blocks merge.
- Threshold lowering requires an explicit reviewed change.

**EP-15.4 — Cost-regression gate on benchmark goals** `[S] [M3]`
Spec: docs/architecture/24-cost-governance.md#244-alerts · docs/architecture/23-evaluation-framework.md#236-acceptance-thresholds-concrete-defaults
Deps: EP-15.3, EP-13.1
**AC:**
- A change inflating benchmark-goal tokens over 10 percent fails CI.

**EP-15.5 — Injection/adversarial corpus v0 plus guardrail-hold test** `[M] [M3]`
Spec: docs/architecture/23-evaluation-framework.md#234-what-gets-evaluated · docs/adr/0025-prompt-injection-posture-capability-boundary.md
Deps: EP-15.1, EP-12.1
**AC:**
- Capability layer holds 100 percent on the known corpus; any miss blocks release.
- Prompt-fence hold-rate reported as telemetry, not a gate.

**EP-15.6 — Model quality registry seed plus refresh job** `[S] [M3]`
Spec: docs/architecture/23-evaluation-framework.md#235-routing-evaluation--the-quality-registry
Deps: EP-15.2, EP-07.4
**AC:**
- Registry seeded from capability tiers; eval runs update scores.
- Router reads quality from the registry, not hardcoded values.

---

## Issue count summary (computed)

| Epic | M0 | M1 | M2 | M3 | Total |
|---|---|---|---|---|---|
| EP-01 Foundations & Developer Experience | 6 | – | – | – | 6 |
| EP-02 Core Contracts & Conformance | 7 | – | – | – | 7 |
| EP-03 Event Spine | 3 | 2 | – | – | 5 |
| EP-04 Data & Tenancy | 4 | 2 | – | – | 6 |
| EP-05 IAM & Authorization | – | 3 | – | 3 | 6 |
| EP-06 API Gateway & Streaming | – | 7 | – | – | 7 |
| EP-07 Model Providers & Router | – | 3 | 5 | – | 8 |
| EP-08 Prompt & Context Assemblers | – | 2 | 4 | – | 6 |
| EP-09 Orchestrator, Session & Working Memory | – | 6 | – | – | 6 |
| EP-10 Agent Runtime & First Agents | – | 2 | 1 | 4 | 7 |
| EP-11 Planning Engine | – | – | – | 7 | 7 |
| EP-12 Tools, MCP & Effect Ledger (minimal) | – | – | – | 7 | 7 |
| EP-13 Cost & Metering | – | 1 | 1 | 2 | 4 |
| EP-14 Observability | – | 3 | 2 | – | 5 |
| EP-15 Evals & Quality Gates | – | – | 3 | 3 | 6 |
| **Total** | **20** | **31** | **16** | **26** | **93** |

Critical-path issues: **21 of 93** — computed by
`tools/program-validator.py cp` as the union of maximum-weight dependency
chains terminating at each milestone-exit node. Counts here are generated,
never hand-edited.
