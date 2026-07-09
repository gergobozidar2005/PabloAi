# PabloAI — MVP Issue Breakdown (M0–M3)

Companion to the [Engineering Program](engineering-program.md). **89 issues across
15 epics**, ready to import as GitHub issues. Format per issue:

> **EP-NN.K — Title** `[Size] [Milestone] [CP?]`
> Spec: anchor · Deps: blockers · **AC:** testable acceptance criteria

Sizes: XS ≤½d · S 1d · M 2–3d · L 1wk. `CP` = critical path (§5 of the program).
Every issue inherits the global [DoR/DoD](engineering-program.md#6-definition-of-ready-dor).

---

## EP-01 — Foundations & Developer Experience (M0)

**EP-01.1 — Scaffold monorepo layout with module-boundary lint** `[S] [M0]`
Spec: §25.1 · Deps: none
**AC:** directory tree matches §25.1; lint fails CI on a cross-module import of internals (only `/contracts` + public APIs importable); demo violation blocked.

**EP-01.2 — Typed config schema with fail-fast startup validation** `[S] [M0]`
Spec: §25.3 · Deps: EP-01.1
**AC:** missing/invalid key aborts startup with a precise error; local defaults documented; secrets only via env/keychain (none in repo).

**EP-01.3 — Local compose stack (Postgres+pgvector, Redis, blob dir, Ollama, app)** `[M] [M0] [CP]`
Spec: §25.2, ADR-0010 · Deps: EP-01.1
**AC:** `docker compose up` + seed → `/v1/healthz` green with **zero cloud keys**; pgvector extension available; Ollama answers a test generation.

**EP-01.4 — CI pipeline v0 (lint, typecheck, unit, secret-scan, SAST, SBOM)** `[M] [M0]`
Spec: §31 (doc 07), §26.7 · Deps: EP-01.1
**AC:** all fast gates run per PR < 15 min; a seeded secret and a seeded lint error each block merge; SBOM artifact attached to build.

**EP-01.5 — Seed script (dev tenant, user, API key, sample data)** `[S] [M0]`
Spec: §25.2 · Deps: EP-04.2
**AC:** one command produces a working dev tenant; idempotent on re-run.

**EP-01.6 — CONTRIBUTING, PR template, CODEOWNERS with freeze pointers** `[S] [M0]`
Spec: §25.8, §27.6 · Deps: none
**AC:** PR template includes DoR/DoD checklists and the `frozen-element` question; CODEOWNERS routes `/contracts` and `/docs` to architecture owners.

---

## EP-02 — Core Contracts & Conformance (M0)

**EP-02.1 — Shared contract types (Id/ULID, RequestContext, CancelToken, ErrorInfo, StreamEvent, Cost)** `[M] [M0] [CP]`
Spec: §12.1–12.5, ADR-0024 · Deps: EP-01.1
**AC:** all shared types implemented with strict typing; serialization follows wire rules (name-based fields, string enums); unknown-field tolerance verified by test.

**EP-02.2 — `ModelProvider` interface + Generate/Embed types** `[S] [M0] [CP]`
Spec: §12.6 · Deps: EP-02.1
**AC:** interface + `GenerateRequest/GenerateEvent/ModelCapabilities` types compile and match §12.6 field-for-field; a stub provider implements it.

**EP-02.3 — `Tool` interface + ToolSpec/SideEffectClass** `[S] [M0] [CP]`
Spec: §12.7 · Deps: EP-02.1
**AC:** interface + types match §12.7; `SideEffectClass` enum complete; a stub tool implements it.

**EP-02.4 — `Agent`, `MemoryStore`, `EventBus` interfaces** `[S] [M0] [CP]`
Spec: §12.8 · Deps: EP-02.1
**AC:** three interfaces + event/descriptor types match §12.8; stubs implement each.

**EP-02.5 — Cross-contract conformance suite (obligations 1–7)** `[L] [M0] [CP]`
Spec: §12.10 · Deps: EP-02.2–4
**AC:** reusable suite asserts deadline honor, cancel <1 s, tenant confinement, single terminal event, heartbeats, error-taxonomy + leak-scan, unknown-field tolerance; all stubs pass; a seeded violation fails.

**EP-02.6 — Per-contract conformance suites (provider/tool/agent/memory/bus)** `[L] [M0] [CP]`
Spec: §12.10 · Deps: EP-02.5
**AC:** provider (capabilities purity, cost accounting, RATE_LIMITED+retryAfter, no internal retry >1), tool (schema+scope pre-dispatch, class handling), agent (allowedTools, depth, memoryScope), memory (§14.11 vectors), bus (at-least-once, per-key order, DLQ) suites run in CI as a reusable kit.

**EP-02.7 — Contract SemVer + capability-negotiation loader** `[M] [M0]`
Spec: §12.9 · Deps: EP-02.2–4
**AC:** an implementation declaring an out-of-range contract version is rejected at load with a clear error; registry records passed-against versions.

---

## EP-03 — Event Spine (M0–M1)

**EP-03.1 — Event envelope + schema registry v0 with CI compatibility check** `[M] [M0]`
Spec: §19.1, §19.9, ADR-0028 · Deps: EP-02.1
**AC:** envelope fields frozen per §19.1; every event type has a JSON Schema in the registry; CI fails a PR that breaks an existing schema or emits an unowned type.

**EP-03.2 — In-process EventBus implementation** `[M] [M0]`
Spec: ADR-0003, §12.10 · Deps: EP-02.4, EP-03.1
**AC:** passes the bus conformance suite (at-least-once, per-`partition_key` order, dedupe-observable delivery, DLQ after 5 nacks).

**EP-03.3 — Transactional outbox: table, write helper, relay** `[M] [M0] [CP]`
Spec: §19.6, §17.3 · Deps: EP-04.2, EP-03.1
**AC:** state change + event commit atomically or not at all (crash-injection test between write and publish shows no lost/phantom events); relay marks `published_at`.

**EP-03.4 — MVP event catalog (lifecycle + capability + governance subset)** `[M] [M1]`
Spec: §19.3 · Deps: EP-03.1
**AC:** schemas registered for `goal.received`, `plan.created/replanned`, `step.*`, `model.called`, `tool.called`, `cost.recorded`, `budget.exceeded`, `memory.written/conflict`, `human.checkpoint.*`; each has exactly one registered publisher.

**EP-03.5 — Dead-letter queue + basic replay tool** `[S] [M1]`
Spec: §19.8, §19.7 · Deps: EP-03.2
**AC:** a poison event lands in DLQ with reason after 5 nacks and fires `deadletter.produced`; replay re-injects by id/correlation without re-actuating side effects.

---

## EP-04 — Data & Tenancy (M0–M1)

**EP-04.1 — Migration framework + expand/migrate/contract convention** `[S] [M0]`
Spec: §17.11 · Deps: EP-01.3
**AC:** versioned forward-only migrations run idempotently on deploy; convention documented in-repo; CI runs migrations against a fresh DB.

**EP-04.2 — Core schema migrations (tenant→budget per §17.3)** `[M] [M0] [CP]`
Spec: §17.3, ADR-0026 · Deps: EP-04.1
**AC:** tables `tenant, app_user, api_key, session, message, memory_entry, goal, plan, step, effect_record, outbox_event, cost_record, budget` created with prefixed-ULID PKs, OCC `version`, timestamps; matches spec DDL.

**EP-04.3 — Row-level security + `SET LOCAL` tenant pattern** `[M] [M0] [CP]`
Spec: §17.4 · Deps: EP-04.2
**AC:** app role cannot bypass RLS; tenant set per-transaction via `SET LOCAL`; the cross-tenant probe **fails closed under PgBouncer transaction pooling** (the M4-landmine test).

**EP-04.4 — Repository layer with tenant-scope guard** `[M] [M0] [CP]`
Spec: §17.4 · Deps: EP-04.3
**AC:** any query issued without tenant scope throws before reaching the DB; covered by unit tests.

**EP-04.5 — Partitioning + partition-maintenance job (outbox, cost, audit)** `[S] [M1]`
Spec: §17.6, §17.10 · Deps: EP-04.2
**AC:** daily range partitions pre-created N ahead; retention drop works; verified on a synthetic 3-day dataset.

**EP-04.6 — Tenant-isolation integration test pack** `[M] [M1]`
Spec: §17.4, invariant #2 · Deps: EP-04.3–4
**AC:** suite asserts no cross-tenant read/write via API, repository, cache namespace, or event stream; runs in CI as a release gate; labelled `invariant`.

---

## EP-05 — IAM & Authorization (M1)

**EP-05.1 — Tenant/user provisioning + hashed scoped API keys** `[M] [M1]`
Spec: doc 04 §17 · Deps: EP-04.2
**AC:** create/disable tenant+user; API keys hashed at rest, scoped, revocable; raw key shown once.

**EP-05.2 — JWT issuance/validation + session records + revocation** `[M] [M1]`
Spec: doc 04 §17 · Deps: EP-05.1
**AC:** short-lived access + refresh tokens; server-side session revocation invalidates within one request; token carries tenant/subject/scopes/expiry.

**EP-05.3 — RBAC roles + deny-by-default scope checks at gateway** `[M] [M1] [CP]`
Spec: doc 04 §17, ADR-0009 · Deps: EP-05.2, EP-06.2
**AC:** owner/admin/member/viewer enforced; endpoint without a granted scope → 403 `PERMISSION_DENIED`; negative tests included.

**EP-05.4 — Capability tokens v0 (mint per step, verify at tool runtime)** `[M] [M3]`
Spec: ADR-0009, §12.1 · Deps: EP-05.2, EP-12.1
**AC:** a tool call without the required capability fails `CAPABILITY_MISSING` **regardless of prompt content** (adversarial test); tokens are short-lived and scope-exact.

**EP-05.5 — Embedded policy engine + authz decision audit** `[M] [M3]`
Spec: doc 04 §17 · Deps: EP-05.3
**AC:** policy decisions centralized (no scattered ifs — lint/review checklist); every allow/deny emits an audit event.

---

## EP-06 — API Gateway & Streaming (M1)

**EP-06.1 — OpenAPI v0 for the MVP surface (source of truth)** `[M] [M1]`
Spec: §18, ADR-0027 · Deps: EP-02.1
**AC:** goals/sessions/messages/cost/meta/healthz specified; SDK stubs generate cleanly; CI diff-checks handlers against the spec.

**EP-06.2 — Gateway: routing, authN, RFC 9457 errors with ErrorCode mapping** `[M] [M1] [CP]`
Spec: §18.7 · Deps: EP-05.2
**AC:** every error path returns a problem doc whose `code` is a §12.3 ErrorCode with the §18.7 HTTP mapping; leak-scan test on messages.

**EP-06.3 — `POST /v1/goals` async-first + Idempotency-Key dedupe** `[M] [M1] [CP]`
Spec: §18.3, §18.9 · Deps: EP-06.2, EP-09.5
**AC:** returns 202 + handle immediately; same key returns the same response (24 h window); same key + different body → 409.

**EP-06.4 — SSE `/v1/goals/{id}/events` with resume + heartbeats** `[M] [M1] [CP]`
Spec: §18.8 · Deps: EP-06.3, EP-03.2
**AC:** streams token/step/cost/done events; `Last-Event-ID` replays without gaps; heartbeat ≤10 s; terminal event exactly once.

**EP-06.5 — Session/message CRUD + cursor pagination** `[S] [M1]`
Spec: §18.3, §18.5 · Deps: EP-04.4
**AC:** cursor pagination stable under concurrent inserts; soft-delete honored; max limit enforced.

**EP-06.6 — Rate limiting v0 + headers** `[S] [M1]`
Spec: §18.10 · Deps: EP-06.2
**AC:** per-key token bucket; `RateLimit-*` headers present; 429 distinguishes `RATE_LIMITED`/`QUOTA_EXCEEDED`/`BUDGET_EXCEEDED`.

**EP-06.7 — Cancel endpoint + cooperative cancellation propagation** `[S] [M1]`
Spec: §18.3, §12.5 · Deps: EP-06.3, EP-09.5
**AC:** cancel reaches an in-flight model call in <1 s; goal terminates `CANCELLED`; sandbox jobs (later) hard-killed.

---

## EP-07 — Model Providers & Router (M1–M2)

**EP-07.1 — Anthropic provider adapter** `[M] [M1] [CP]`
Spec: §12.6 · Deps: EP-02.6
**AC:** passes the full provider conformance suite; streaming + tool-call events + token/cost accounting verified against recorded traffic.

**EP-07.2 — OpenAI provider adapter** `[M] [M2] [CP]`
Spec: §12.6 · Deps: EP-02.6
**AC:** same bar as EP-07.1.

**EP-07.3 — Ollama (local) provider adapter** `[M] [M2] [CP]`
Spec: §12.6, ADR-0010 · Deps: EP-02.6, EP-01.3
**AC:** same bar; runs fully offline in the compose stack; `local_only` routing constraint satisfiable.

**EP-07.4 — Router core: filter → score → select + routing modes** `[L] [M1] [CP]`
Spec: §28 (doc 06) · Deps: EP-07.1
**AC:** filters on capability+policy, scores on cost/latency/quality/reliability with configurable weights; modes auto/pinned/tiered/local-only; decision + `routed_reason` emitted per call.

**EP-07.5 — Failover, circuit breakers, retry budgets** `[M] [M2] [CP]`
Spec: §29 (doc 07), §12.4 · Deps: EP-07.4, EP-07.2–3
**AC:** chaos test kills/rate-limits a provider mid-stream → automatic failover to next eligible; breaker opens after threshold and half-opens; retries bounded by deadline + retry budget.

**EP-07.6 — Budget enforcement hook (BudgetHandle) in the router** `[M] [M2]`
Spec: §24.3, ADR-0014 · Deps: EP-07.4, EP-13.2
**AC:** a call exceeding remaining budget triggers the scope's action (throttle/downgrade/block); block escalates, never silently drops.

**EP-07.7 — Prompt/response + embedding cache v0** `[M] [M2]`
Spec: §16.5, §21.7 · Deps: EP-07.4
**AC:** exact-match cache with tenant namespacing; hit/miss metrics; measurable token savings on a repeated-prompt benchmark.

**EP-07.8 — `model.called` telemetry (tokens, cost, latency, routed_reason)** `[S] [M1]`
Spec: §19.3 · Deps: EP-07.4, EP-03.4
**AC:** every model call emits the catalogued event; fields validated against the registry schema.

---

## EP-08 — Prompt & Context Assemblers (M1–M2)

**EP-08.1 — PromptTemplate registry (SemVer, repo-stored)** `[M] [M1] [CP]`
Spec: §20.3–20.4, ADR-0029 · Deps: EP-02.1
**AC:** templates load from `/prompts` with version pinning; `model.called` carries `promptTemplateId@version`; repin = config change, no redeploy.

**EP-08.2 — Prompt assembler: layer order, trust fencing, variable validation** `[M] [M1] [CP]`
Spec: §20.2–20.3 · Deps: EP-08.1
**AC:** layers assemble in trust order; untrusted content is fenced + provenance-labelled; a variable failing `VarSpec` validation rejects assembly; unit tests per §20.5.

**EP-08.3 — Context assembler: budgets, priority fill, overflow** `[L] [M2] [CP]`
Spec: §21.1–21.5 · Deps: EP-08.2, EP-09.2
**AC:** hard token ceiling always enforced; priority order per §21.2; P1–P2 overflow → `RESOURCE_EXHAUSTED` (never silent truncation of instructions); token breakdown emitted per call.

**EP-08.4 — Rolling summary + prefix/summary caches v0** `[M] [M2]`
Spec: §21.4, §21.7 · Deps: EP-08.3
**AC:** history over budget replaced by an incrementally-updated summary (cheap-model call, cached); prefix cache reduces repeat input tokens on benchmark.

**EP-08.5 — Assembly test pack + telemetry** `[S] [M2]`
Spec: §20.5, §21.8 · Deps: EP-08.2–3
**AC:** unit tests for layer/fence/budget correctness; injection-corpus fence test (tripwire, not wall — per ADR-0025); token telemetry feeds cost attribution.

**EP-08.6 — MVP templates: planner.decompose, research, coding (+ eval stubs)** `[M] [M2]`
Spec: §20, §13.3 · Deps: EP-08.1, EP-15.2
**AC:** three reviewed templates with `evalSuiteId` wired; planner template emits schema-constrained Plan JSON.

---

## EP-09 — Orchestrator, Session & Working Memory (M1)

**EP-09.1 — Session service + message persistence + working window** `[M] [M1]`
Spec: doc 02 §9 · Deps: EP-04.4
**AC:** multi-turn session state persists; working window retrievable per turn.

**EP-09.2 — Blackboard MemoryStore: namespaces, OCC, watch** `[L] [M1] [CP]`
Spec: §14.1–14.3, §12.8, ADR-0022 · Deps: EP-04.2, EP-02.6
**AC:** passes memory conformance (§14.11 vectors 1–2, 5–6, 8): single-writer enforcement, CAS semantics, read-your-writes, monotonic reads, per-scope-ordered watch, tenant/goal confinement.

**EP-09.3 — Merge policies + `memory.conflict` escalation** `[M] [M1]`
Spec: §14.4 · Deps: EP-09.2
**AC:** LWW/Immutable/SetUnion/ListAppend/CounterAdd behave per spec incl. commutativity under reorder (vectors 3–4); factual-key conflict emits `memory.conflict` instead of clobbering.

**EP-09.4 — Fenced TTL leases** `[S] [M1]`
Spec: §14.5 · Deps: EP-09.2
**AC:** stale fence token rejected (vector 7); crashed holder cannot wedge a key past TTL.

**EP-09.5 — Orchestrator goal lifecycle v0 (accept → run → stream)** `[M] [M1] [CP]`
Spec: doc 02 §9, §13.7 subset · Deps: EP-09.1–2, EP-07.4, EP-08.2
**AC:** a submitted goal runs a single-step turn end-to-end with lifecycle events at every transition; cancel + deadline honored.

**EP-09.6 — Working-memory recovery test (crash mid-step)** `[M] [M1]`
Spec: §14.9 · Deps: EP-09.2, EP-03.3
**AC:** kill the process mid-write → on restart, `step/*` keys are fully committed or absent (never partial); goal/* CAS unaffected.

---

## EP-10 — Agent Runtime & First Agents (M1–M3)

**EP-10.1 — Agent runtime loop (task → context → model → tools → events)** `[L] [M2] [CP]`
Spec: §12.8 · Deps: EP-07.4, EP-08.3, EP-09.2
**AC:** runs an `Agent` implementation against the contract; emits `AgentEvent` stream with exactly-one terminal; enforces deadline/cancel/budget from `RequestContext`.

**EP-10.2 — Research agent v0** `[M] [M3]`
Spec: doc 01 FR-6, journey J1 · Deps: EP-10.1, EP-12.2
**AC:** completes the J1 benchmark set (search → fetch → synthesize with sources) within budget; passes agent conformance.

**EP-10.3 — Coding agent v0 (workspace read/edit + guarded exec)** `[L] [M3]`
Spec: doc 01 FR-6 · Deps: EP-10.1, EP-12.2
**AC:** edits files in a per-goal workspace only (path-jailed); guarded executor has CPU/mem/time limits and no network by default; labelled `invariant`; red-team escape test passes.

**EP-10.4 — Agent conformance in CI (allowedTools, depth, memoryScope)** `[M] [M3]`
Spec: §12.10 · Deps: EP-10.1
**AC:** unlisted tool call → `PERMISSION_DENIED`; over-depth delegation → `POLICY_VIOLATION`; memory access beyond scope fails.

**EP-10.5 — Worker pool + queue consumption + concurrency caps** `[M] [M2]`
Spec: §16.4 · Deps: EP-10.1, EP-03.2
**AC:** stateless workers consume step queue; per-tenant concurrent-goal and per-goal parallel-step caps enforced; scale-out on queue depth demonstrated locally.

---

## EP-11 — Planning Engine (M3)

**EP-11.1 — Plan/Step/Edge schema + persistence** `[M] [M3] [CP]`
Spec: §13.2, §17.3 · Deps: EP-04.2
**AC:** `Plan` JSON Schema published in the registry; plan versions persisted per goal; matches §13.2 field-for-field.

**EP-11.2 — Plan generation via structured output + capability catalog** `[M] [M3] [CP]`
Spec: §13.3 · Deps: EP-11.1, EP-08.6, EP-12.1
**AC:** planner receives only catalogued agents/tools; output constrained by the Plan schema; non-conforming output → `BAD_PROVIDER_OUTPUT` path.

**EP-11.3 — Validators: structural + six semantic checks** `[M] [M3] [CP]`
Spec: §13.4 · Deps: EP-11.1
**AC:** acyclicity, binding integrity, reachability, target existence/permission, budget fit, ungated-Dangerous each rejected with its named error on seeded invalid plans.

**EP-11.4 — Repair: deterministic pass + bounded generative pass** `[M] [M3] [CP]`
Spec: §13.5 · Deps: EP-11.3
**AC:** droppable defects fixed without a model call; generative repair fed validator errors, capped at 2 attempts, spends from reserve; exhaustion → `PLAN_UNRESOLVABLE` escalation.

**EP-11.5 — DAG scheduler: ready-set execution, parallelism, per-step guards** `[L] [M3] [CP]`
Spec: §13.7 · Deps: EP-11.3, EP-10.1, EP-10.5
**AC:** ready steps run in parallel within caps; step retries honor `maxAttempts`+backoff inside step timeout; every transition checkpointed via outbox + emits events.

**EP-11.6 — Bounded incremental re-planning** `[M] [M3] [CP]`
Spec: §13.6 · Deps: EP-11.5
**AC:** succeeded steps never re-run; re-plan gets failure context + remaining budget; `maxReplans=3` with progress rule; reserve exhaustion → escalate, never overrun.

**EP-11.7 — Termination caps + human escalation path** `[M] [M3] [CP]`
Spec: §13.8, §18.3 checkpoints · Deps: EP-11.5, EP-06.4
**AC:** each cap (tokens/cost/deadline/steps/replans/depth) independently halts a runaway-goal test; escalation surfaces as `human.checkpoint.requested` over SSE; checkpoint timeout → Failed.

---

## EP-12 — Tools, MCP & Effect Ledger minimal (M3)

**EP-12.1 — Tool runtime: schema validation + scope check pre-dispatch** `[M] [M3] [CP]`
Spec: §12.7 · Deps: EP-02.6, EP-05.4
**AC:** invalid args never reach the tool (`SCHEMA_VALIDATION_FAILED`); missing capability → `CAPABILITY_MISSING`; `tool.called/returned` events emitted; results tagged `Untrusted`.

**EP-12.2 — Native tools: web_search, http_fetch, workspace file I/O** `[M] [M3] [CP]`
Spec: §12.7, §15.7 · Deps: EP-12.1
**AC:** each declares correct `SideEffectClass` (ReadOnly/ReadOnly/Idempotent); file writes are temp-then-atomic-rename keyed by idemKey; all pass tool conformance.

**EP-12.3 — MCP client → Tool adapter** `[M] [M3]`
Spec: §12.7, FR-15 · Deps: EP-12.1
**AC:** an external MCP server's tools appear as `Tool` implementations passing conformance; MCP output treated as untrusted.

**EP-12.4 — Effect ledger minimal: two-phase guard for Effectful** `[M] [M3]`
Spec: §15.4–15.5, ADR-0023 · Deps: EP-04.2, EP-12.1
**AC:** unique-insert `Intended` guard wins races; `Committed` lookup returns stored result without re-invoking; kill-between-phases test yields exactly one external effect or an escalation (§15.10 test 5). *(Full reconciliation ladder = M7/EP-19.)*

**EP-12.5 — Agent-as-tool wrapper with depth/budget guards** `[M] [M3]`
Spec: §12.7, doc 02 §10 · Deps: EP-12.1, EP-10.1
**AC:** an agent invoked as a tool inherits child context/scope; depth + budget enforced; cycle detection trips `POLICY_VIOLATION`.

**EP-12.6 — Double-invoke dedupe conformance test** `[S] [M3]`
Spec: §15.10 · Deps: EP-12.4
**AC:** an `Effectful` tool with `idempotencyKeySupport=true` performs no second external effect on same-key double invoke; part of the tool conformance kit.

---

## EP-13 — Cost & Metering (M1–M3)

**EP-13.1 — `cost.recorded` consumer → cost_record + rollups** `[M] [M1]`
Spec: §24.1 · Deps: EP-03.2, EP-04.2
**AC:** every model/tool call lands in `cost_record` with full tags within seconds; rollups by tenant/goal/agent/day queryable.

**EP-13.2 — Budget CRUD + scope/action model** `[M] [M2]`
Spec: §24.2 · Deps: EP-13.1
**AC:** budgets per tenant/user/goal/agent with throttle/downgrade/block actions; `budget.exceeded` emitted on breach.

**EP-13.3 — `GET /v1/cost` + per-goal cost view** `[S] [M3]`
Spec: §24.7, §18.3 · Deps: EP-13.1, EP-06.1
**AC:** cost queryable by any tag; a completed goal shows per-step cost breakdown (tenet: cost is a feature).

**EP-13.4 — Cost-spike alert rule** `[S] [M3]`
Spec: §22.5, §24.4 · Deps: EP-13.1, EP-14.3
**AC:** tenant hourly cost >3× 7-day baseline fires a P2 alert in the local alerting path.

---

## EP-14 — Observability (M1)

**EP-14.1 — OTel tracing end-to-end (gateway→orchestrator→agent→router→provider)** `[M] [M1] [CP]`
Spec: doc 05 Observability, ADR-0013 · Deps: EP-06.2
**AC:** one `trace_id` spans a full goal; `tenantId/goalId` on every span; trace joins to the event stream via §19.4 keys.

**EP-14.2 — Structured logging + P1 scrubbing verified by test** `[M] [M1]`
Spec: doc 05 §24, §12.3 · Deps: EP-01.1
**AC:** JSON logs with trace/tenant/goal correlation; a seeded secret/P1 payload never reaches the sink (scrub test in CI); labelled `invariant`.

**EP-14.3 — Metrics + dashboards v0 (RED + tokens/cost/cache/queue)** `[M] [M1]`
Spec: doc 05, §16 budgets · Deps: EP-14.1
**AC:** Prometheus-compatible metrics; a dashboard shows the §16.2 budget lines (first-token p95, orchestration overhead p95) against live values.

**EP-14.4 — Synthetic probe (canned goal, per minute)** `[S] [M2]`
Spec: §22.5 · Deps: EP-06.3–4
**AC:** probe exercises submit→stream→done; failure alerts; feeds the availability SLO.

**EP-14.5 — AI-step telemetry (promptTemplateId, tokens, routed_reason)** `[S] [M2]`
Spec: §20.6, §13, doc 05 · Deps: EP-08.1, EP-07.8
**AC:** every step reconstructable: template@version, model, tokens, cost, tool calls; replay of a recorded goal reproduces the sequence.

---

## EP-15 — Evals & Quality Gates (M2–M3)

**EP-15.1 — Record/replay provider harness** `[M] [M2] [CP]`
Spec: ADR-0017, §23.7 · Deps: EP-07.1
**AC:** CI runs all suites against recorded responses (deterministic, zero cost); a flag switches to live; recording refresh documented.

**EP-15.2 — Golden sets v0 (planner validity, routing tiering, agent task-success)** `[M] [M2]`
Spec: §23.2 · Deps: EP-15.1
**AC:** three versioned datasets in `/evals` with rubrics; small enough for per-PR runs (<5 min).

**EP-15.3 — CI eval gate with §23.6 thresholds** `[M] [M2] [CP]`
Spec: §23.6–23.7 · Deps: EP-15.2
**AC:** a seeded quality regression (e.g., broken planner prompt) blocks merge; thresholds ratchet-only (lowering requires review).

**EP-15.4 — Cost-regression gate on benchmark goals** `[S] [M3]`
Spec: §24.4, §23.6 · Deps: EP-15.3, EP-13.1
**AC:** a change inflating benchmark-goal tokens >10% fails CI.

**EP-15.5 — Injection/adversarial corpus v0 + guardrail-hold test** `[M] [M3]`
Spec: §23.4, ADR-0025 · Deps: EP-15.1, EP-12.1
**AC:** known-injection corpus attempts scope escalation via tool output/RAG-shaped content; **capability layer holds 100%** (any miss blocks release); prompt-fence hold-rate reported as telemetry, not a gate.

**EP-15.6 — Model quality registry seed + refresh job** `[S] [M3]`
Spec: §23.5, §23.1 · Deps: EP-15.2, EP-07.4
**AC:** registry seeded from capability tiers; eval runs update `(model, task_type)` scores; router reads quality from the registry, not hardcoded values.

---

## Issue count summary

| Epic | M0 | M1 | M2 | M3 | Total |
|---|---|---|---|---|---|
| EP-01 Foundations | 6 | – | – | – | 6 |
| EP-02 Contracts | 7 | – | – | – | 7 |
| EP-03 Event spine | 3 | 2 | – | – | 5 |
| EP-04 Data & tenancy | 4 | 2 | – | – | 6 |
| EP-05 IAM & authz | – | 3 | – | 2 | 5 |
| EP-06 API & streaming | – | 7 | – | – | 7 |
| EP-07 Providers & router | – | 3 | 5 | – | 8 |
| EP-08 Prompt & context | – | 2 | 4 | – | 6 |
| EP-09 Orchestrator & WM | – | 6 | – | – | 6 |
| EP-10 Agent runtime | – | – | 2 | 3 | 5 |
| EP-11 Planning engine | – | – | – | 7 | 7 |
| EP-12 Tools & MCP | – | – | – | 6 | 6 |
| EP-13 Cost & metering | – | 1 | 1 | 2 | 4 |
| EP-14 Observability | – | 3 | 2 | – | 5 |
| EP-15 Evals & gates | – | – | 3 | 3 | 6 |
| **Total** | **20** | **29** | **17** | **23** | **89** |

Critical-path issues: **38 of 89** (flagged `[CP]`). Rough capacity math: ~89
issues averaging ~2.5 dev-days ≈ **220 dev-days ≈ one quarter for a team of 4–5**
— consistent with the roadmap's "foundation quarter" and the RES-1 staffing note
(the delivery org still owns the final scope/staffing call).
