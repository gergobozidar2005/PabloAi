# 18 — API Specification (OpenAPI-ready)

**Phase 2 / M2.** Closes readiness-review **M2** (no API contract / no error
taxonomy). An OpenAPI-ready REST + streaming specification: resources, endpoints,
auth, request/response models, pagination/filter/sort, the full error taxonomy →
HTTP mapping, streaming, rate limiting, idempotency, and compatibility rules.
Conventions recorded in [ADR-0027](../adr/0027-rest-api-conventions.md); builds on
[API Strategy §16](04-apis-and-security.md#16-api-strategy) and
[Core Contracts §12](12-core-contracts.md).

> This is the **contract**; the OpenAPI YAML is generated from it and is the
> machine source of truth ([ADR-0008](../adr/0008-api-first-transport-strategy.md)).
> Types reference the IDL in [§12](12-core-contracts.md).

---

## 18.1 Conventions

- **Base path & version:** `https://{cell}.api.pabloai.com/v1`. One integer major
  version in the path; additive changes are backward-compatible within `v1`
  (§18.10).
- **Media types:** `application/json` for control; `text/event-stream` (SSE) for
  streaming; `application/json` problem responses use
  [RFC 9457 Problem Details](https://www.rfc-editor.org/rfc/rfc9457) (§18.7).
- **IDs** are the prefixed `Id` type ([§12.1](12-core-contracts.md#121-notation--shared-conventions)).
- **Every request** may carry `Idempotency-Key` (mutating calls, §18.9),
  `traceparent` (W3C trace), and `X-Tenant` is derived from auth, never trusted
  from the client.
- **Timestamps** RFC3339 UTC; **money** as integer `amount_micros` + `currency`.

---

## 18.2 Authentication & authorization (wire)

- **Bearer tokens:** `Authorization: Bearer <jwt>` (human/OAuth) or
  `Authorization: Bearer <api_key>` (machine). Tokens carry tenant, subject,
  scopes, expiry ([§17 AuthN/Z](04-apis-and-security.md#17-authentication--authorization)).
- **Scopes** gate endpoints (e.g. `goals:write`, `kb:read`, `admin:tenants`);
  missing scope → `403 PERMISSION_DENIED`. Deny-by-default.
- **Capability tokens** for delegated tool/agent execution are internal
  ([ADR-0009](../adr/0009-authz-rbac-plus-capability-tokens.md)); not client-facing.

---

## 18.3 Resources & endpoints

Primary resources. All list endpoints share pagination/filter/sort (§18.5). `*`
marks streaming-capable.

### Goals (the core abstraction — submit a goal, get a handle)
| Method | Path | Purpose |
|---|---|---|
| `POST` | `/v1/goals` | Submit a goal; returns `202` + `Goal` handle immediately (async-first) |
| `GET` | `/v1/goals/{id}` | Get goal state (status, plan version, cost) |
| `GET`* | `/v1/goals/{id}/events` | **SSE stream** of the goal's tokens/steps/progress (§18.8) |
| `POST` | `/v1/goals/{id}/cancel` | Cooperative cancel ([§12.5](12-core-contracts.md#125-cancellation-behaviour-shared)) |
| `POST` | `/v1/goals/{id}/checkpoints/{cid}` | Resolve a human-in-the-loop checkpoint (approve/reject/edit) |
| `GET` | `/v1/goals/{id}/plan` | Current validated plan (DAG) |
| `GET` | `/v1/goals` | List/filter goals |

### Sessions & messages
| `POST/GET/PATCH/DELETE` | `/v1/sessions[/{id}]` | Session CRUD (soft-delete) |
| `GET` | `/v1/sessions/{id}/messages` | Conversation history |

### Memory
| `GET` | `/v1/memory` | Inspect long-term memory (user/tenant scope) |
| `PATCH/DELETE` | `/v1/memory/{id}` | Edit/forget a memory (user control, privacy) |

### Knowledge
| `POST` | `/v1/kb/documents` | Ingest a document/URL (async job; returns job handle) |
| `GET` | `/v1/kb/documents[/{id}]` | List/get documents |
| `DELETE` | `/v1/kb/documents/{id}` | Delete (triggers erasure of chunks/embeddings, §17.9) |
| `POST` | `/v1/kb/query` | Retrieval (hybrid RAG) with citations — used by agents & directly |

### Plugins / registry / agents
| `GET` | `/v1/registry/plugins` | Discover available plugins/agents/tools |
| `POST/DELETE` | `/v1/tenants/{t}/plugins` | Install/uninstall (grant scopes) |
| `GET` | `/v1/agents` | List agents + descriptors |

### Cost & budgets
| `GET` | `/v1/cost` | Query cost by tenant/user/goal/agent/time (§24) |
| `GET/PUT` | `/v1/budgets` | Read/set budgets & enforcement action |

### Admin / IAM
| `*` | `/v1/tenants`, `/v1/users`, `/v1/api-keys`, `/v1/roles` | Tenant/user/key/role management (admin scopes) |
| `GET` | `/v1/audit` | Export audit events (compliance) |

### System
| `GET` | `/v1/healthz`, `/v1/readyz` | Liveness/readiness |
| `GET` | `/v1/meta/models` | Available models + capabilities (router view) |

---

## 18.4 Request/response models (representative)

```jsonc
// POST /v1/goals  (request)
{
  "session_id": "ses_…",          // optional; created if absent
  "goal": "Compare 3 vector DBs and recommend one",
  "inputs": { },                   // structured inputs (optional)
  "mode": "auto",                  // auto|pinned|tiered|local_only (routing, §28)
  "budget": { "max_cost_micros": 500000, "deadline_ms": 120000 }, // optional overrides
  "constraints": { "providers_allow": ["anthropic","local"] }     // optional policy
}
// → 202 Accepted
{
  "id": "gol_…",
  "status": "Executing",
  "session_id": "ses_…",
  "stream_url": "/v1/goals/gol_…/events",
  "created_at": "2026-07-09T12:00:00Z"
}
```

```jsonc
// POST /v1/kb/query  (request)
{ "query": "hybrid retrieval tradeoffs", "top_k": 8, "rerank": false, "collections": ["doc_…"] }
// → 200
{
  "results": [
    { "chunk_id":"chk_…","document_id":"doc_…","score":0.82,
      "text":"…","citation":{ "source":"…","location":"p.4" } }
  ],
  "usage": { "input": 12, "output": 0 }, "cost": { "amount_micros": 40 }
}
```

All models are specified as JSON Schemas in the OpenAPI doc; the above are
illustrative shapes, not the full schema.

---

## 18.5 Pagination, filtering, sorting

- **Cursor pagination** (stable under inserts): `?limit=50&cursor=<opaque>`;
  responses return `{ "data": [...], "next_cursor": "…"|null }`. Max `limit` 100.
- **Filtering:** typed query params per resource (e.g.
  `/v1/goals?status=Executing&created_after=…`). Unknown filters → `400`.
- **Sorting:** `?sort=created_at&order=desc` (allow-listed fields only).
- Cursor encodes the sort key + id for deterministic ordering.

---

## 18.6 Status codes

| Code | Used for |
|---|---|
| `200` | Successful read/update |
| `201` | Resource created (sync) |
| `202` | Accepted — async work started (goals, ingest jobs) |
| `204` | Deleted / no content |
| `400` | Validation / malformed request |
| `401` | Unauthenticated |
| `403` | Authenticated but not permitted (scope/capability) |
| `404` | Not found (or hidden by tenant scope) |
| `409` | Conflict (version/idempotency mismatch) |
| `422` | Semantically invalid (e.g., unsatisfiable budget) |
| `429` | Rate limited / quota / budget exceeded (with `Retry-After`) |
| `499` | Client closed request (cancellation) |
| `500` | Internal |
| `503` | Dependency/provider unavailable (with `Retry-After`) |

---

## 18.7 Error taxonomy → HTTP (closes review M2 error gap)

Every error is an RFC 9457 problem document whose `code` is a
[Core Contracts `ErrorCode`](12-core-contracts.md#123-error-model-shared) — one
taxonomy from contract to wire:

```jsonc
// application/problem+json
{
  "type": "https://docs.pabloai.com/errors/BUDGET_EXCEEDED",
  "title": "Budget exceeded",
  "status": 429,
  "code": "BUDGET_EXCEEDED",       // ErrorCode enum
  "category": "Resource",          // ErrorCategory
  "retryable": false,
  "retry_after_ms": null,
  "trace_id": "…",
  "detail": "Goal budget of $0.50 exhausted"
}
```

| ErrorCode | HTTP |
|---|---|
| `INVALID_ARGUMENT`, `SCHEMA_VALIDATION_FAILED` | 400 |
| `UNAUTHENTICATED` | 401 |
| `PERMISSION_DENIED`, `CAPABILITY_MISSING`, `POLICY_VIOLATION` | 403 |
| `NOT_FOUND` | 404 |
| `ALREADY_EXISTS` | 409 |
| `FAILED_PRECONDITION` | 409/422 |
| `RATE_LIMITED`, `QUOTA_EXCEEDED`, `BUDGET_EXCEEDED`, `RESOURCE_EXHAUSTED` | 429 |
| `DEADLINE_EXCEEDED` | 504 |
| `CANCELLED` | 499 |
| `PROVIDER_UNAVAILABLE` | 503 |
| `PROVIDER_ERROR`, `BAD_PROVIDER_OUTPUT`, `INTERNAL` | 500 |

Messages/detail are secret-free ([§12.3](12-core-contracts.md#123-error-model-shared)).

---

## 18.8 Streaming endpoints (SSE)

`GET /v1/goals/{id}/events` returns `text/event-stream`. Each SSE `event:` maps to
an [`AgentEvent`/goal lifecycle event](12-core-contracts.md#128-contract-3-agent--memorystore-eventbus):

```
event: step.started      data: {"step_id":"stp_…","target":"research"}
event: token             data: {"text":"Comparing "}
event: tool.called       data: {"name":"web_search","call_id":"…"}
event: checkpoint        data: {"cid":"…","kind":"approve_diff"}   // human-in-loop pause
event: cost              data: {"amount_micros":1200}
event: done              data: {"status":"Completed"}
```

- **Resumable:** `Last-Event-ID` header replays from the last delivered event
  (backed by the goal's event log).
- **Heartbeats** every ≤10 s (`event: heartbeat`).
- WebSocket upgrade available for bidirectional/interruptible sessions
  ([§16 transports](04-apis-and-security.md#16-api-strategy)).

---

## 18.9 Idempotency (wire ↔ effect ledger)

- **All mutating POSTs** accept `Idempotency-Key: <client-uuid>`. The gateway
  stores `(tenant, key) → response` for 24 h: a retried request with the same key
  returns the **same response**, never duplicating the action.
- For `POST /v1/goals`, the idempotency key also seeds the goal's effect-ledger key
  space ([§15](15-side-effects-idempotency.md)) so client retries never launch
  duplicate goals or duplicate side effects.
- Missing key on a mutating call is allowed but the client owns the duplicate risk.
- Key reuse with a **different body** → `409` (`ALREADY_EXISTS`).

---

## 18.10 Rate limiting & quotas

- Per **API key / tenant / endpoint-class** token-bucket limits; response headers:
  `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset`; on exceed → `429`
  + `Retry-After`.
- Separate, higher-cost limits for expensive endpoints (goal submission, ingest).
- Quotas (monthly caps) and **budget enforcement** (§24) surface as `429` with a
  distinguishing `code` (`RATE_LIMITED` vs `QUOTA_EXCEEDED` vs `BUDGET_EXCEEDED`).
- Concurrency caps (per-tenant max concurrent goals) enforced at submission
  ([Capacity §16.4](16-capacity-and-cost-model.md#164-compute-sizing-workers--services)).

---

## 18.11 API compatibility rules (public contract)

Aligned with contract SemVer ([§12.9](12-core-contracts.md#129-versioning-strategy--compatibility-guarantees),
[ADR-0024](../adr/0024-core-contract-conventions.md)) and frozen in
[Architecture Freeze §27](27-architecture-freeze.md):

- **Backward-compatible (no version bump):** add endpoints, add optional request
  fields, add response fields, add new enum values, add new error codes.
  **Clients MUST ignore unknown fields** and tolerate unknown enum values.
- **Breaking (new major `/v2`):** remove/rename fields, change types/semantics,
  remove endpoints/enum values, tighten validation.
- **Deprecation:** deprecated elements carry a `Deprecation` + `Sunset` header and
  are supported ≥ 6 months; announced in the changelog and registry.
- No breaking change ships to `/v1` — ever. This is a frozen guarantee.
