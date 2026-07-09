# 12 — Core Contracts Specification

**Resolves review blocker C1 (P0-1).** Turns the prose "narrow waist" of
[System Architecture §7](02-system-architecture.md#the-three-fundamental-contracts-the-narrow-waist)
into stable, implementable contracts that independent teams can build against.

> **This is a specification, not code.** Interfaces are given in a **language-
> neutral IDL** (defined in §12.1). No production implementation is provided.
> Conventions here (streaming, errors, cancellation, versioning) are decided in
> [ADR-0024](../adr/0024-core-contract-conventions.md).

---

## 12.1 Notation & shared conventions

### IDL primitives

| Notation | Meaning |
|---|---|
| `struct Name { field: Type }` | Product type (record). Fields required unless marked `?`. |
| `field?: T` | Optional/nullable field. |
| `T[]` | Ordered list. `Map<K,V>` associative map. |
| `enum E { A, B }` | Closed enumeration (string-serialized). |
| `OneOf<A \| B>` | Tagged union; wire form carries a `kind` discriminator. |
| `Stream<T>` | Asynchronous, ordered, back-pressured sequence of `T` (see §12.2). |
| `interface I { m(args) -> R }` | Behavioural contract; `m` is an async operation returning `R` (or a `Stream`). |
| `@since 1.2` / `@deprecated 2.0` | Version annotations (see §12.9). |

### Shared scalar types (used by all contracts)

```idl
type Id            = string   // opaque, URL-safe, ≤128 chars, prefixed by kind e.g. "gol_", "stp_"
type Timestamp     = string   // RFC3339 UTC, millisecond precision
type DurationMs    = int64    // non-negative milliseconds
type TenantId      = Id
type TraceId       = string   // W3C traceparent-compatible
type Json          = value    // arbitrary JSON value
type Micros        = int64    // money in micro-units of USD (1 USD = 1_000_000); avoids float

struct TokenUsage { input: int32; output: int32; cachedInput?: int32 }

struct Cost {
  amount: Micros              // computed cost for this operation
  currency: string = "USD"
  usage?: TokenUsage
  estimated: bool             // true if derived from list price, not a billed figure
}
```

### RequestContext — threaded through **every** contract call

This is the single most important shared type: it carries identity, tenancy,
budget, deadline, cancellation, and tracing. **No core operation exists without
it.** It is how tenant isolation, cost enforcement, timeouts, and cancellation
are made structural rather than optional.

```idl
struct RequestContext {
  tenantId:      TenantId
  principal:     Principal          // who/what is acting (user, agent, service)
  goalId?:       Id                 // present once a goal exists
  stepId?:       Id                 // present within a plan step
  traceId:       TraceId
  deadline:      Timestamp          // absolute wall-clock deadline for this call
  cancel:        CancelToken        // see §12.5
  budget:        BudgetHandle       // remaining token/$ budget, see Cost & Metering
  capabilities:  Capability[]       // scoped grants for this call (see AuthZ / ADR-0009)
  attributes:    Map<string,string> // propagated baggage (locale, feature flags…)
}

struct Principal { kind: enum{ User, Agent, Service }; id: Id; onBehalfOf?: Id }
```

**Invariant:** an implementation MUST NOT perform tenant-scoped work using any
identity other than `ctx.tenantId`/`ctx.principal`, and MUST reject a call whose
`deadline` is already past with `DEADLINE_EXCEEDED` before doing work.

---

## 12.2 Streaming behaviour (shared)

Streaming is used by `ModelProvider`, `Agent`, and (optionally) `Tool`. All
streams obey one model:

- **Ordered, at-most-once, back-pressured.** The consumer pulls; the producer
  MUST NOT outrun a slow consumer (bounded buffer, then block/pause upstream).
- **A stream is a sequence of typed events terminated by exactly one terminal
  event**: either `Done{...}` (success, carries final aggregates) or an error
  surfaced as an `Error` event (see §12.4). No events follow the terminal event.
- **Partial results are committed knowledge.** Anything emitted before a mid-
  stream failure is valid and MAY be retained (e.g., tokens already streamed to a
  user). Recovery/retry logic lives above the contract (Workflow/Agent), not
  inside the stream.
- **Heartbeats.** A producer that is alive but silent for > `heartbeatInterval`
  (default 10 s) MUST emit a `Heartbeat` event so idleness is distinguishable
  from a hang.
- **Cancellation** (§12.5) causes the stream to terminate promptly with
  `CANCELLED`.

```idl
// Generic stream envelope reused by all streaming contracts
struct StreamEvent<T> = OneOf<
    Item<T>                       // a payload chunk
  | Heartbeat{ at: Timestamp }
  | Done{ at: Timestamp; usage?: TokenUsage; cost?: Cost }
  | Error{ error: ErrorInfo }     // terminal; see §12.4
>
```

---

## 12.3 Error model (shared)

One error taxonomy across all contracts. Errors are **typed, categorized by
retryability, and never leak secrets**.

```idl
struct ErrorInfo {
  code:        ErrorCode
  category:    ErrorCategory
  retryable:   bool
  message:     string             // human-readable, MUST be secret-free
  retryAfter?: DurationMs         // hint for RATE_LIMITED / UNAVAILABLE
  details?:    Map<string,Json>   // structured, non-sensitive
  cause?:      ErrorInfo          // wrapped upstream error
  traceId:     TraceId
}

enum ErrorCategory { Client, Auth, Policy, Resource, Provider, Timeout, Cancelled, Internal }

enum ErrorCode {
  // Client (4xx-like) — NOT retryable
  INVALID_ARGUMENT, SCHEMA_VALIDATION_FAILED, NOT_FOUND, ALREADY_EXISTS, FAILED_PRECONDITION,
  // Auth / Policy — NOT retryable without a change
  UNAUTHENTICATED, PERMISSION_DENIED, CAPABILITY_MISSING, POLICY_VIOLATION,
  // Resource / budget
  BUDGET_EXCEEDED, QUOTA_EXCEEDED, RATE_LIMITED /*retryable*/, RESOURCE_EXHAUSTED,
  // Provider / dependency — usually retryable / failover-eligible
  PROVIDER_ERROR, PROVIDER_UNAVAILABLE, BAD_PROVIDER_OUTPUT,
  // Time / lifecycle
  DEADLINE_EXCEEDED, CANCELLED,
  // Catch-all
  INTERNAL
}
```

**Rules (normative):**
- `retryable` is authoritative; callers MUST NOT retry a non-retryable error.
- `RATE_LIMITED`, `PROVIDER_UNAVAILABLE`, `RESOURCE_EXHAUSTED`, `INTERNAL` are the
  only default-retryable codes; retries use exponential backoff + jitter and are
  bounded by `ctx.deadline` and the retry budget ([Reliability §29](07-reliability-and-quality.md#29-failure-recovery-strategy)).
- `BAD_PROVIDER_OUTPUT` is retryable **at the Router level** (failover to another
  model), not by blind repeat.
- Messages and `details` MUST be scrubbed of secrets and P1 data (verified by a
  test, per [Security](04-apis-and-security.md)).

---

## 12.4 Timeout behaviour (shared)

- **Deadlines, not durations.** Every call carries an absolute `ctx.deadline`.
  Implementations propagate the *remaining* budget to downstream calls (a tool
  called by an agent gets `min(remaining, toolMax)`).
- On deadline expiry an implementation MUST stop work, release resources, and
  surface `DEADLINE_EXCEEDED` (as a stream `Error` for streaming calls).
- **Default deadlines** (overridable by policy; see [Capacity Model](16-capacity-and-cost-model.md#performance-budgets)):
  model call 60 s · tool call 30 s · code-exec tool 120 s · browser tool 90 s ·
  plan step 300 s · goal 3600 s. These are budgets, enforced, not advisory.
- A call MUST NOT extend its own deadline. Only the Orchestrator/Workflow, which
  owns the goal, may grant a fresh deadline to a *new* attempt.

---

## 12.5 Cancellation behaviour (shared)

```idl
interface CancelToken {
  isCancelled() -> bool
  reason() -> enum{ UserAbort, DeadlineExceeded, BudgetExceeded, ParentCancelled, PolicyStop }?
  onCancel(handler)                 // register cleanup
}
```

- **Cooperative + hierarchical.** Cancelling a goal cancels its steps, their
  agent calls, model calls, and tool calls (token propagates down `RequestContext`).
- Implementations MUST check `ctx.cancel` at every await point / loop iteration and
  terminate promptly (target < 1 s to abandon in-flight work; sandboxes are hard-
  killed on cancel).
- Cancellation is **not** an error to be retried; it terminates with `CANCELLED`.
- **Side-effect safety on cancel** is governed by the effect ledger
  ([§15](15-side-effects-idempotency.md)) — a cancelled step whose effect already
  committed is reconciled, not silently dropped.

---

## 12.6 Contract 1 — `ModelProvider`

Normalizes every LLM vendor to one shape so the Router and Agents never branch on
vendor. See [ADR-0002](../adr/0002-provider-tool-agent-plugin-contracts.md).

```idl
interface ModelProvider {
  // Static, cacheable capability description used by the Model Router.
  capabilities() -> ModelCapabilities

  // Streaming generation. The ONLY generation entry point; non-streaming callers
  // consume the stream to completion.
  generate(ctx: RequestContext, req: GenerateRequest) -> Stream<GenerateEvent>

  // Optional: embeddings. Providers without embeddings return CAPABILITY_MISSING.
  embed(ctx: RequestContext, req: EmbedRequest) -> EmbedResponse

  // Liveness/health for the Router's circuit breaker; cheap, no model call.
  health() -> HealthStatus
}

struct ModelCapabilities {
  providerId:   Id
  models:       ModelDescriptor[]
}

struct ModelDescriptor {
  modelId:        string
  contextTokens:  int32
  maxOutputTokens:int32
  modalities:     enum{ Text, Image, Audio }[]   // input modalities supported
  toolCalling:    bool
  jsonMode:       bool                 // can constrain output to a JSON schema
  priceInput:     Micros               // per 1K input tokens
  priceOutput:    Micros               // per 1K output tokens
  latencyClass:   enum{ Fast, Medium, Slow }
  qualityTier:    enum{ Basic, Standard, Advanced }  // seeded; refined by eval registry (§16, ADR-0021 sibling)
}

struct GenerateRequest {
  modelId:      string
  messages:     Message[]              // system/user/assistant/tool roles
  tools?:       ToolSpec[]             // tool schemas offered to the model
  toolChoice?:  enum{ Auto, None, Required }
  outputSchema?:JsonSchema             // when jsonMode/structured output required
  maxTokens?:   int32
  temperature?: float
  stop?:        string[]
  metadata:     Map<string,string>     // e.g. promptTemplateId (see Prompt Arch)
}

struct Message {
  role:    enum{ System, User, Assistant, Tool }
  content: ContentPart[]               // text and/or media parts
  toolCallId?: Id                      // for role=Tool results
  // Untrusted content is tagged so the model layer can boundary-mark it (see §18).
  trust:   enum{ Trusted, Untrusted } = Trusted
}

struct ContentPart = OneOf< Text{text:string} | Image{ref:BlobRef} | Audio{ref:BlobRef} >

// Streamed generation events (specialization of StreamEvent):
struct GenerateEvent = OneOf<
    TextDelta{ text: string }
  | ToolCall{ id: Id; name: string; arguments: Json }   // model requests a tool
  | Reasoning{ text: string }          // optional visible chain-of-thought summary
  | Heartbeat{ at: Timestamp }
  | Done{ at: Timestamp; finishReason: enum{ Stop, Length, ToolCalls, ContentFilter }; usage: TokenUsage; cost: Cost }
  | Error{ error: ErrorInfo }
>

struct EmbedRequest  { modelId: string; inputs: string[]; }
struct EmbedResponse { vectors: float[][]; dims: int32; usage: TokenUsage; cost: Cost; modelId: string }
struct HealthStatus  { healthy: bool; latencyMsP50?: int32; note?: string }
```

**Behavioural requirements:**
- `capabilities()` MUST be pure and cache-safe (no per-call variation).
- A provider MUST surface vendor rate limits as `RATE_LIMITED` with `retryAfter`.
- A provider MUST NOT retry internally beyond one transport-level retry; retry/
  failover policy belongs to the Model Router (single owner of that decision).
- Structured output: if `outputSchema` is set and the model cannot comply, the
  provider emits `BAD_PROVIDER_OUTPUT` (Router may failover).

---

## 12.7 Contract 2 — `Tool`

One shape for native tools, MCP tools, code exec, browser, and **agent-as-tool**.
See [ADR-0002](../adr/0002-provider-tool-agent-plugin-contracts.md),
[ADR-0009](../adr/0009-authz-rbac-plus-capability-tokens.md).

```idl
interface Tool {
  spec() -> ToolSpec
  invoke(ctx: RequestContext, call: ToolCall) -> OneOf< ToolResult | Stream<ToolEvent> >
}

struct ToolSpec {
  name:          string              // stable, unique within a registry namespace
  version:       SemVer
  description:   string              // model-facing; used for tool selection
  inputSchema:   JsonSchema
  outputSchema:  JsonSchema
  requiredScopes:Capability[]        // least-privilege grants this tool needs
  sideEffects:   SideEffectClass     // see §15 — drives idempotency handling
  idempotencyKeySupport: bool        // true if the tool honors caller idempotency keys
  timeoutMsMax:  DurationMs
  cost?:         Cost                // static cost hint if known (e.g. paid API)
}

// Central to P0-4. Declares what a tool does to the world.
enum SideEffectClass {
  Pure,          // no external effect, deterministic (calculator) — freely retryable
  ReadOnly,      // external read, no mutation (search, GET) — freely retryable
  Idempotent,    // mutation safe to repeat with same key (PUT, upsert)
  Effectful,     // non-idempotent mutation (send email, POST charge) — ledger-guarded
  Dangerous      // effectful + high impact (payments, deploy) — requires human gate
}

struct ToolCall {
  callId:        Id
  name:          string
  arguments:     Json                // MUST validate against inputSchema
  idempotencyKey?: string            // supplied by caller for Effectful/Idempotent tools (§15)
  trust:         enum{ Trusted, Untrusted } = Untrusted   // args derived from model output are untrusted
}

struct ToolResult {
  callId:   Id
  output:   Json                     // MUST validate against outputSchema
  cost?:    Cost
  effects?: EffectRecord[]           // committed effects, for the ledger (§15)
}

struct ToolEvent = StreamEvent<Json>  // for long-running/streaming tools
```

**Behavioural requirements:**
- The runtime validates `arguments` against `inputSchema` **before** dispatch;
  invalid → `SCHEMA_VALIDATION_FAILED` (never reaches the tool).
- The runtime enforces `requiredScopes` against `ctx.capabilities` **before**
  dispatch; missing → `CAPABILITY_MISSING`.
- `Effectful`/`Dangerous` tools MUST be invoked through the effect ledger
  ([§15](15-side-effects-idempotency.md)); `Dangerous` additionally requires an
  approved human-checkpoint capability in `ctx`.
- Tool output is **untrusted data** and is boundary-tagged before re-entering any
  model context ([§18](04-apis-and-security.md#18-security-architecture)).
- Agent-as-tool: an `Agent` is exposed as a `Tool` whose `invoke` runs the agent;
  it inherits depth/budget guards ([Agent Comms](02-system-architecture.md#10-agent-communication-model)).

---

## 12.8 Contract 3 — `Agent`  (+ `MemoryStore`, `EventBus`)

### `Agent`

```idl
interface Agent {
  descriptor() -> AgentDescriptor
  handle(ctx: RequestContext, task: AgentTask) -> Stream<AgentEvent>
}

struct AgentDescriptor {
  agentId:      Id
  version:      SemVer
  purpose:      string
  modelPolicy:  ModelPolicy          // routing hints: qualityTier, allow/deny providers, tier
  allowedTools: string[]             // tool names this agent may call (allow-list)
  memoryScope:  enum{ None, Session, Tenant }   // max memory visibility (§14)
  maxDelegationDepth: int32          // guard against recursion (§10)
}

struct AgentTask {
  taskId:     Id
  goal:       string                 // natural-language sub-goal
  inputs:     Map<string,Json>       // structured inputs from the plan
  context:    ContextBundle          // assembled working memory + retrieved knowledge (§14, §16)
}

struct AgentEvent = OneOf<
    StepThought{ text: string }
  | ToolCallRequested{ call: ToolCall }
  | ToolResultObserved{ callId: Id; summaryRef: BlobRef }
  | Delegated{ toAgentId: Id; taskId: Id }
  | Partial{ output: Json }          // incremental structured result
  | Heartbeat{ at: Timestamp }
  | Done{ at: Timestamp; output: Json; usage: TokenUsage; cost: Cost }
  | Error{ error: ErrorInfo }
>
```

### `MemoryStore` (internal, stable) — full semantics in [§14](14-working-memory-consistency.md)

```idl
interface MemoryStore {
  read(ctx, query: MemoryQuery) -> MemoryPage
  // Optimistic-concurrency write: fails with FAILED_PRECONDITION on version mismatch (§14).
  write(ctx, ops: MemoryOp[], expect?: VersionVector) -> WriteAck
  watch(ctx, scope: MemoryScopeRef) -> Stream<MemoryChange>   // for blackboard updates
}
struct MemoryOp = OneOf< Put{key,value,ttl?} | Merge{key,patch} | Delete{key} >
struct WriteAck { version: VersionVector; applied: Id[] }
```

### `EventBus` (internal, stable) — full semantics in [ADR-0003](../adr/0003-event-bus-as-the-integration-spine.md)

```idl
interface EventBus {
  publish(ctx, events: Event[]) -> PublishAck    // via transactional outbox
  subscribe(ctx, filter: EventFilter, group: string) -> Stream<Delivery>  // at-least-once, per-key ordered
}
struct Delivery { event: Event; ack: () -> void; nack: (requeue:bool) -> void; deliveryCount: int32 }
```

---

## 12.9 Versioning strategy & compatibility guarantees

Decided in [ADR-0024](../adr/0024-core-contract-conventions.md). Contracts are the
platform's public backbone; stability is a feature.

- **SemVer per contract**, versioned independently (`ModelProvider@1.4`, etc.).
- **Backward-compatible (MINOR)**: adding optional fields, new enum *values that
  clients may safely ignore*, new methods with safe defaults, new error codes in
  an existing category. Consumers MUST tolerate unknown fields and unknown enum
  values (treat unknown `GenerateEvent`/`ErrorCode` as ignorable/`INTERNAL`
  respectively) — the **"ignore-unknown" rule**.
- **Breaking (MAJOR)**: removing/renaming a field, tightening a type, changing
  semantics, removing an error code. Requires a new major version.
- **Deprecation window**: a deprecated element is marked `@deprecated <version>`
  and supported for **≥ 2 MINOR releases or 6 months, whichever is longer**, then
  removed only in a MAJOR bump. Announced in the changelog + registry.
- **Wire compatibility**: fields are serialized by name; ordering is not
  significant; enums are strings. This makes the "ignore-unknown" rule enforceable.
- **Capability negotiation**: at load time the runtime reads a plugin's declared
  supported contract range (`>=1.2 <2.0`); an out-of-range plugin is rejected with
  a clear error, never loaded partially.

---

## 12.10 Conformance requirements

Every implementation of a contract MUST pass the contract's **conformance test
suite** (shipped by core, per [ADR-0017](../adr/0017-testing-including-ai-evals.md))
before it may be registered. The suite is normative; these are its obligations.

**All contracts:**
1. Honor `ctx.deadline` (rejects past deadlines; stops at expiry).
2. Honor `ctx.cancel` (< 1 s to abandon; terminates `CANCELLED`).
3. Never perform work outside `ctx.tenantId`/`ctx.capabilities` (isolation test).
4. Emit exactly one terminal stream event; nothing after it (streaming contracts).
5. Emit `Heartbeat` under enforced silence.
6. Return only taxonomy `ErrorCode`s with correct `retryable`; leak-scan passes
   (no secrets/P1 in messages/details).
7. Tolerate unknown fields/enum values (forward-compat test).

**`ModelProvider`:** deterministic `capabilities()`; correct token/cost accounting
within tolerance; `RATE_LIMITED` carries `retryAfter`; structured-output failure →
`BAD_PROVIDER_OUTPUT`; no internal retry beyond one.

**`Tool`:** input/output validated against schema; `requiredScopes` enforced pre-
dispatch; `SideEffectClass` honored (an `Effectful` tool declaring
`idempotencyKeySupport=true` MUST de-dupe by key — verified by a double-invoke
test, §15); `Dangerous` refuses without human-gate capability.

**`Agent`:** respects `allowedTools` (calling an unlisted tool → `PERMISSION_DENIED`);
respects `maxDelegationDepth` (cycle/over-depth → `POLICY_VIOLATION`); respects
`memoryScope`.

**`MemoryStore`:** optimistic-concurrency semantics (§14 conformance vectors);
`watch` delivers changes in per-scope order.

**`EventBus`:** at-least-once delivery; per-key ordering; idempotent re-delivery
(duplicate `event.id` observable by consumers); dead-letter after N nacks.

> A registry entry records the contract versions an implementation passed against,
> so incompatibilities are caught at install time, not runtime.
