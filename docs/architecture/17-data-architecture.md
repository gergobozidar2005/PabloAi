# 17 — Canonical Data Architecture

**Phase 2 / M1.** Closes readiness-review **M1** (no data model). Turns "Postgres
is the system of record" into a concrete, implementation-ready schema: domain
model, aggregates, keys, tenancy, migrations, indexing, partitioning, soft-delete,
audit, and lifecycle. Conventions recorded in
[ADR-0026](../adr/0026-data-model-and-tenancy-conventions.md).

> Schemas are given in **PostgreSQL-flavoured DDL as specification** (types,
> keys, indexes). This is a data contract, not application code. Aligns with
> [ADR-0005](../adr/0005-postgres-pgvector-first-datastore.md) (Postgres+pgvector)
> and the ownership map in [Data Flow §12](02-system-architecture.md#12-data-flow).

---

## 17.1 Domain model & aggregate boundaries

Aggregates follow the **single-writer rule** — each is owned by exactly one
service, and cross-aggregate references are **by id only** (no cross-aggregate FKs
that would block a future service split, per
[ADR-0001](../adr/0001-modular-monolith-over-microservices.md)). Within an
aggregate, FKs enforce integrity normally (this refines review issue N2: FKs are
used *inside* an aggregate, avoided *across* aggregate boundaries).

```mermaid
erDiagram
    TENANT ||--o{ USER : has
    TENANT ||--o{ APIKEY : has
    TENANT ||--o{ SESSION : owns
    SESSION ||--o{ MESSAGE : contains
    SESSION ||--o{ GOAL : spawns
    GOAL ||--|| PLAN : "current version"
    PLAN ||--o{ STEP : contains
    GOAL ||--o{ MEMORY_ENTRY : "blackboard (working)"
    GOAL ||--o{ EFFECT_RECORD : "side-effects"
    GOAL ||--o{ COST_RECORD : accrues
    TENANT ||--o{ MEMORY_LT : "long-term memory"
    TENANT ||--o{ KB_DOCUMENT : owns
    KB_DOCUMENT ||--o{ KB_CHUNK : "chunked into"
    KB_CHUNK ||--|| KB_EMBEDDING : "embedded as"
    TENANT ||--o{ PLUGIN_INSTALL : installs
    TENANT ||--o{ BUDGET : configures
    TENANT ||--o{ AUDIT_EVENT : records
```

| Aggregate (root) | Owning service | Members |
|---|---|---|
| **Tenant** | IAM | Tenant, User, ApiKey, Role, Membership |
| **Session** | Session Service | Session, Message, MemoryEntry (working) |
| **Goal** | Workflow Engine | Goal, Plan, Step, EffectRecord, OutboxEvent |
| **Memory (LT)** | Memory Service | MemoryLT (episodic/semantic/procedural) |
| **Knowledge** | Knowledge Service | KbDocument, KbChunk, KbEmbedding, IngestJob |
| **Cost** | Cost & Metering | CostRecord, Budget, UsageRollup |
| **Registry** | Plugin Registry | Plugin, PluginInstall, PluginVersion |
| **Audit** | Observability | AuditEvent (append-only) |

---

## 17.2 Conventions (apply to every table)

- **Primary keys:** typed, prefixed, sortable IDs (`ULID` under the hood, rendered
  with a kind prefix — `ten_`, `usr_`, `ses_`, `gol_`, `pln_`, `stp_`, `mem_`,
  `doc_`, `chk_`, `eff_`, `cst_`, `evt_`, `aud_`). Prefix = the `Id` type from
  [Core Contracts §12.1](12-core-contracts.md#121-notation--shared-conventions).
  ULID gives k-sortable, index-friendly, globally-unique keys without a central
  sequence (safe across cells).
- **Tenant column:** every tenant-owned table has `tenant_id ten_… NOT NULL` and
  is protected by **row-level security** (§17.4).
- **Timestamps:** `created_at`, `updated_at` (`timestamptz`, UTC). Triggers keep
  `updated_at` current.
- **Optimistic concurrency:** mutable rows carry `version int NOT NULL DEFAULT 0`;
  updates use `WHERE version = :expected` (aligns with OCC in
  [§14](14-working-memory-consistency.md)).
- **Soft-delete:** `deleted_at timestamptz NULL` where UX/recovery needs it
  (§17.8); hard-delete is a separate audited pipeline (§17.9).
- **Money:** `int8` micro-USD (`Micros`), never float.
- **Money/tokens provenance:** cost/usage rows are immutable once written.

---

## 17.3 Core schema (specification DDL)

Representative tables; abbreviated to the fields that carry architectural meaning.

```sql
-- ===== Tenant aggregate (IAM) =====
CREATE TABLE tenant (
  id            text PRIMARY KEY,                 -- ten_…
  name          text NOT NULL,
  region        text NOT NULL,                    -- residency / cell pin
  tier          text NOT NULL DEFAULT 'standard', -- standard|enterprise
  isolation     text NOT NULL DEFAULT 'shared',   -- shared|schema|database (§17.4)
  status        text NOT NULL DEFAULT 'active',
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE app_user (
  id            text PRIMARY KEY,                 -- usr_…
  tenant_id     text NOT NULL REFERENCES tenant(id),
  email         citext NOT NULL,
  status        text NOT NULL DEFAULT 'active',
  created_at    timestamptz NOT NULL DEFAULT now(),
  deleted_at    timestamptz,
  UNIQUE (tenant_id, email)
);

CREATE TABLE api_key (
  id            text PRIMARY KEY,                 -- key_…
  tenant_id     text NOT NULL REFERENCES tenant(id),
  hash          bytea NOT NULL,                   -- argon2/sha256 of the key; never store raw
  scopes        jsonb NOT NULL DEFAULT '[]',
  created_at    timestamptz NOT NULL DEFAULT now(),
  revoked_at    timestamptz,
  UNIQUE (tenant_id, hash)
);

-- ===== Session aggregate =====
CREATE TABLE session (
  id            text PRIMARY KEY,                 -- ses_…
  tenant_id     text NOT NULL,
  user_id       text NOT NULL,
  title         text,
  status        text NOT NULL DEFAULT 'active',
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now(),
  deleted_at    timestamptz
);

CREATE TABLE message (
  id            text PRIMARY KEY,                 -- msg_…
  tenant_id     text NOT NULL,
  session_id    text NOT NULL REFERENCES session(id),
  role          text NOT NULL,                    -- system|user|assistant|tool
  content       jsonb NOT NULL,                   -- ContentPart[]
  trust         text NOT NULL DEFAULT 'trusted',  -- trusted|untrusted (§18 security)
  created_at    timestamptz NOT NULL DEFAULT now()
);

-- working-memory blackboard (hot); see §14 for concurrency semantics
CREATE TABLE memory_entry (
  tenant_id     text NOT NULL,
  goal_id       text NOT NULL,
  key           text NOT NULL,                    -- step/… | goal/… | agent/… | input/…
  value         jsonb NOT NULL,                   -- MemoryValue (data+provenance+trust)
  merge_policy  text NOT NULL DEFAULT 'lww',
  version       bigint NOT NULL DEFAULT 0,        -- per-key OCC version
  updated_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, goal_id, key)
);

-- ===== Goal aggregate (Workflow Engine) =====
CREATE TABLE goal (
  id            text PRIMARY KEY,                 -- gol_…
  tenant_id     text NOT NULL,
  session_id    text NOT NULL,
  status        text NOT NULL,                    -- see §13.7 lifecycle
  budget        jsonb NOT NULL,                   -- PlanBudget
  deadline      timestamptz NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now(),
  version       int NOT NULL DEFAULT 0
);

CREATE TABLE plan (
  id            text PRIMARY KEY,                 -- pln_…
  tenant_id     text NOT NULL,
  goal_id       text NOT NULL REFERENCES goal(id),
  version       int NOT NULL,                     -- re-plan increments (§13)
  status        text NOT NULL,
  graph         jsonb NOT NULL,                   -- steps[] + edges[] (the DAG)
  created_by    text NOT NULL,                    -- planner|replan|human
  created_at    timestamptz NOT NULL DEFAULT now(),
  UNIQUE (goal_id, version)
);

CREATE TABLE step (
  id            text PRIMARY KEY,                 -- stp_…
  tenant_id     text NOT NULL,
  goal_id       text NOT NULL,
  plan_id       text NOT NULL REFERENCES plan(id),
  kind          text NOT NULL,                    -- AgentTask|ToolCall|Human|SubPlan
  target        text NOT NULL,
  status        text NOT NULL,                    -- StepStatus
  attempt       int NOT NULL DEFAULT 0,
  guard         jsonb NOT NULL,                   -- StepGuard
  output_ref    text,                             -- blob ref for large outputs
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now()
);

-- effect ledger (§15) — the idempotency guard
CREATE TABLE effect_record (
  idem_key      text PRIMARY KEY,                 -- deterministic key (§15.3)
  tenant_id     text NOT NULL,
  goal_id       text NOT NULL,
  step_id       text NOT NULL,
  tool_name     text NOT NULL,
  class         text NOT NULL,                    -- SideEffectClass
  phase         text NOT NULL,                    -- Intended|Committed|Failed|Compensated
  request       jsonb NOT NULL,                   -- redacted args
  external_ref  text,
  result        jsonb,
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now()
);

-- transactional outbox (§11, §19) — events committed with state
CREATE TABLE outbox_event (
  id            text PRIMARY KEY,                 -- evt_…
  tenant_id     text NOT NULL,
  aggregate     text NOT NULL,                    -- goal|session|…
  aggregate_id  text NOT NULL,
  type          text NOT NULL,                    -- e.g. step.succeeded (§19)
  schema_ver    int  NOT NULL,
  payload       jsonb NOT NULL,
  correlation_id text NOT NULL,                   -- goalId (§19.4)
  causation_id  text,                             -- event that caused this
  trace_id      text NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT now(),
  published_at  timestamptz                       -- NULL until relayed to broker
) PARTITION BY RANGE (created_at);

-- ===== Cost aggregate =====
CREATE TABLE cost_record (
  id            text PRIMARY KEY,                 -- cst_…
  tenant_id     text NOT NULL,
  goal_id       text,
  step_id       text,
  agent_id      text,
  provider      text,
  model         text,
  tokens_in     int,
  tokens_out    int,
  amount_micros bigint NOT NULL,
  estimated     boolean NOT NULL DEFAULT false,
  created_at    timestamptz NOT NULL DEFAULT now()
) PARTITION BY RANGE (created_at);

CREATE TABLE budget (
  id            text PRIMARY KEY,
  tenant_id     text NOT NULL,
  scope         text NOT NULL,                    -- tenant|user|goal|agent
  scope_id      text,
  period        text NOT NULL,                    -- day|month|per_goal
  limit_micros  bigint NOT NULL,
  action        text NOT NULL DEFAULT 'throttle', -- throttle|downgrade|block (§24)
  updated_at    timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, scope, scope_id, period)
);

-- ===== Knowledge aggregate =====
CREATE TABLE kb_document (
  id            text PRIMARY KEY,                 -- doc_…
  tenant_id     text NOT NULL,
  source        text NOT NULL,
  content_hash  bytea NOT NULL,                   -- dedupe / incremental re-ingest
  acl           jsonb NOT NULL DEFAULT '{}',      -- who can retrieve
  version       int NOT NULL DEFAULT 1,
  created_at    timestamptz NOT NULL DEFAULT now(),
  deleted_at    timestamptz,
  UNIQUE (tenant_id, content_hash)
);

CREATE TABLE kb_chunk (
  id            text PRIMARY KEY,                 -- chk_…
  tenant_id     text NOT NULL,
  document_id   text NOT NULL REFERENCES kb_document(id) ON DELETE CASCADE,
  ordinal       int NOT NULL,
  text          text NOT NULL,
  parent_ref    text                             -- parent-doc expansion
);

CREATE TABLE kb_embedding (
  chunk_id      text PRIMARY KEY REFERENCES kb_chunk(id) ON DELETE CASCADE,
  tenant_id     text NOT NULL,
  embed_model   text NOT NULL,                    -- model id + version (M5 migration)
  embed_version int  NOT NULL,
  vector        vector(1024) NOT NULL             -- pgvector
);

-- ===== Long-term memory =====
CREATE TABLE memory_lt (
  id            text PRIMARY KEY,                 -- mem_…
  tenant_id     text NOT NULL,
  owner_scope   text NOT NULL,                    -- user|tenant|agent
  owner_id      text,
  tier          text NOT NULL,                    -- episodic|semantic|procedural
  content       jsonb NOT NULL,
  salience      real NOT NULL DEFAULT 0.5,
  confidence    real,
  provenance    jsonb NOT NULL,
  embed_model   text,
  embed_version int,
  vector        vector(1024),
  last_used_at  timestamptz,
  created_at    timestamptz NOT NULL DEFAULT now(),
  archived_at   timestamptz                       -- decay/forget (§13 memory)
);

-- ===== Audit (append-only, Observability) =====
CREATE TABLE audit_event (
  id            text PRIMARY KEY,                 -- aud_…
  tenant_id     text NOT NULL,
  actor         jsonb NOT NULL,                   -- Principal
  action        text NOT NULL,
  resource      text NOT NULL,
  decision      text,                             -- allow|deny (authz)
  detail        jsonb,
  trace_id      text,
  created_at    timestamptz NOT NULL DEFAULT now()
) PARTITION BY RANGE (created_at);
```

---

## 17.4 Multi-tenancy strategy (closes review M4 — RLS + pooling)

Three isolation levels, selectable per tenant via `tenant.isolation`
([ADR-0005](../adr/0005-postgres-pgvector-first-datastore.md)):

1. **`shared`** (default): shared tables, `tenant_id` on every row, **row-level
   security** enforced:
   ```sql
   ALTER TABLE session ENABLE ROW LEVEL SECURITY;
   CREATE POLICY tenant_isolation ON session
     USING (tenant_id = current_setting('app.tenant_id', true));
   ```
2. **`schema`**: schema-per-tenant for large/regulated tenants.
3. **`database`**: database-per-tenant (enterprise/residency).

**RLS-with-pooling pattern (the landmine, resolved):** the app connects as a
**non-superuser role that cannot bypass RLS**, and sets the tenant on **every
transaction** with `SET LOCAL app.tenant_id = :tid` (transaction-scoped, so it is
safe under **PgBouncer transaction pooling** — a plain session-level `SET` is
forbidden). The repository layer refuses any query issued without a tenant scope
set. This makes cross-tenant access structurally impossible even under a bug
(defense-in-depth with app-layer scoping). Verified by the isolation conformance
test ([§7 Testing](07-reliability-and-quality.md)).

---

## 17.5 Indexing strategy

| Table | Indexes (beyond PK) | Rationale |
|---|---|---|
| session | `(tenant_id, user_id, updated_at desc)` | list a user's sessions |
| message | `(tenant_id, session_id, created_at)` | render a conversation |
| goal | `(tenant_id, status)`, `(tenant_id, created_at)` | dashboards, scheduling |
| step | `(tenant_id, goal_id)`, `(status) WHERE status in ('Ready','Running')` partial | scheduler hot path |
| effect_record | PK on `idem_key` (unique guard), `(tenant_id, goal_id)` | dedupe lookup |
| cost_record | `(tenant_id, created_at)`, `(tenant_id, goal_id)` | rollups, per-goal cost |
| kb_embedding | **HNSW** on `vector` (pgvector) + `(tenant_id, embed_model, embed_version)` | ANN search + re-embed filtering |
| memory_lt | HNSW on `vector`, `(tenant_id, owner_scope, owner_id, tier)`, `(salience)` | recall + decay scans |
| audit_event | `(tenant_id, created_at)`, `(tenant_id, action)` | compliance queries |

All multi-tenant indexes are **`tenant_id`-leading** so RLS-filtered scans stay
selective.

---

## 17.6 Partitioning strategy

High-volume, append-heavy, time-series tables are **range-partitioned by day**:
`outbox_event`, `cost_record`, `audit_event` (and `message`/`step` if volume
warrants). Benefits: cheap retention (drop old partitions), bounded index size,
parallel vacuum. A scheduled job pre-creates the next N daily partitions and drops
partitions past the retention window (§17.10). Vector tables are **not**
time-partitioned (query pattern is ANN, not time-range); they scale via the
pgvector→dedicated-vector-DB trigger ([Capacity §16.6](16-capacity-and-cost-model.md#166-storage--database-sizing)).

---

## 17.7 Versioning (data)

- **Row version** (`version int`) for OCC on mutable aggregates.
- **Plan version** (`plan.version`) for re-planning history — old versions retained
  for audit/replay.
- **Document/embedding version** (`kb_document.version`, `kb_embedding.embed_version`)
  so a re-embed or re-ingest doesn't orphan citations and enables the **embedding-
  migration backfill** (closes review M5): dual-write new `embed_version`, backfill,
  atomically switch retrieval to the new version, drop the old.
- **Schema migrations** are the DDL version (§17.11).

---

## 17.8 Soft-delete vs. hard-delete

- **Soft-delete** (`deleted_at`) for user-facing recoverable objects (sessions,
  documents, users): filtered out by default views; recoverable within a window.
- **Hard-delete pipeline** (privacy, §17.9): an audited job that *physically*
  removes rows and derived data.
- RLS policies also filter `deleted_at IS NULL` in default read paths.

---

## 17.9 Hard-delete / erasure pipeline (GDPR-grade)

A deletion request (user or tenant) enqueues an audited **erasure job** that
propagates across **every** store that holds the subject's data — closing the gap
where the prior spec merely asserted this:

1. Primary rows (Postgres, all aggregates referencing the subject).
2. Derived long-term memory (`memory_lt` where provenance ⊇ subject).
3. Vector indexes (`kb_embedding`, `memory_lt.vector`).
4. Object storage blobs (originals, extracted text, artifacts, exports).
5. Caches (Redis namespaces).
6. Backups: tombstoned and purged within the **backup retention window** (§22),
   documented as the residual erasure latency.
Each step emits an `audit.erasure.*` event; the job is idempotent and resumable
(uses the same effect-ledger discipline as §15).

---

## 17.10 Data lifecycle & retention (by classification)

Ties data classes ([§12 Data Flow](02-system-architecture.md#data-classification-drives-encryption-retention-residency)) to concrete retention:

| Data | Class | Default retention | Mechanism |
|---|---|---|---|
| Secrets | P0 | n/a (secrets manager) | never in DB |
| Messages, working memory | P1 | session + configurable (default 180 d) | soft-delete → erasure |
| Long-term memory | P1 | until decayed/deleted | decay job + erasure |
| KB documents/embeddings | P1 | until deleted | versioned + erasure |
| Cost records | P2 | 400 d (billing/audit) | partition drop |
| Audit events | P2 | 400 d (compliance), configurable longer | partition drop, immutable |
| Outbox events | P2 | 30 d after publish | partition drop |
| Traces/metrics/logs | P2 | 15–30 d (see §22) | pipeline TTL |

Retention values are **tenant-overridable within compliance bounds**; enterprise
tenants may extend audit retention.

---

## 17.11 Migration strategy

- **Forward-only, versioned, reviewed** migrations (one tool, e.g. a
  migrations directory with sequential versioned files); applied idempotently on
  deploy ([CI/CD §31](07-reliability-and-quality.md#cicd-recommendations-31)).
- **Expand → migrate → contract** for zero-downtime: add new columns/tables
  (expand), backfill + dual-write, switch reads, then remove the old (contract) in
  a later release — never a breaking change in a single deploy.
- **No cross-aggregate FKs** so a future service extraction doesn't require
  untangling foreign keys (refines N2 — integrity within aggregate via FK, across
  aggregate via id + events).
- Migrations are **tested against a production-like snapshot** in CI and are
  **reversible** or paired with a tested rollback.
