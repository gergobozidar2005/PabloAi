# 03 — Data, Memory & Knowledge

Covers spec sections **13–15**: Memory Architecture, Knowledge Architecture (+RAG),
Database Strategy.

---

## 13. Memory Architecture

Memory is what makes PabloAI more than a stateless chatbot. We model it as
**tiers with explicit promotion/decay**, not one undifferentiated store.

> The **concurrency and consistency** model for the hot working-memory
> "blackboard" (how parallel steps and multiple agents read/write it safely) is a
> separate, detailed spec: [14 — Working Memory Consistency](14-working-memory-consistency.md)
> ([ADR-0022](../adr/0022-working-memory-consistency.md)). This section covers the
> *tiers and lifecycle*; doc 14 covers *correctness under concurrency*.

### Memory tiers

| Tier | Lifetime | Contents | Store | Access pattern |
|---|---|---|---|---|
| **Working (short-term)** | One session | Current goal, recent turns, scratch/blackboard, active plan | Postgres row + Redis cache | Read every turn; small, fast |
| **Episodic (medium-term)** | Weeks, decays | Summaries of past sessions/tasks & outcomes | Postgres + vector | Recalled by similarity to current goal |
| **Semantic (long-term)** | Durable | Stable facts, user preferences, entities/relationships | Postgres (+ optional graph) + vector | Recalled by entity/topic |
| **Procedural** | Durable | Learned "how to do X" — successful plans/tool-sequences as reusable templates | Postgres | Suggested to Planner |

### Lifecycle: capture → consolidate → recall → decay

```mermaid
flowchart LR
    T[Turn / step] --> WM[Working memory]
    WM -->|session ends / async| CON[Consolidation job\nsummarize · dedupe · extract facts]
    CON --> EP[Episodic]
    CON --> SEM[Semantic]
    CON --> PROC[Procedural]
    Q[New goal] --> REC[Recall\nhybrid retrieval + recency + salience]
    EP & SEM & PROC --> REC --> CTX[Context assembly]
    DECAY[Decay/forget job\nage · low-salience · superseded] -.-> EP
```

- **Consolidation** is performed by the **Memory Agent** (an internal agent) on a
  schedule and at session end: it summarizes, extracts durable facts, deduplicates
  against existing memory, and links entities. This is where "learning from prior
  interactions" (FR-24) lives — bounded and auditable.
- **Recall** ranks candidates by a blend of semantic similarity, recency, and a
  salience score (usage count, user confirmation). Only the top-K within a token
  budget enter the model context.
- **Decay / forgetting** is a first-class feature: old, low-salience, or
  superseded memories are down-weighted then archived. Prevents unbounded growth
  and stale context.

### Governance of memory (critical, often ignored)

- **Scoped by owner**: user-level, tenant-level, and agent-level memory are
  separate namespaces; recall never crosses tenants.
- **Provenance**: every memory records where it came from (session, source,
  confidence). Agents can distrust low-confidence memory.
- **User control**: memory is viewable, editable, exportable, and deletable
  (a "memory inspector" is a V1 UI). Deletion is honored downstream (see Privacy).
- **No silent behavior change**: learned procedural memory is *suggested*, not
  silently applied, until validated — respecting "never silent" from FR-24.

See [ADR-0006](../adr/0006-memory-tiering-and-consolidation.md).

---

## 14. Knowledge Architecture & RAG

Knowledge = **external/reference information** (documents, sites, data) as opposed
to memory (the system's own experience). It powers grounded, cited answers.

### Ingestion pipeline (async, idempotent, resumable)

```mermaid
flowchart LR
    SRC[Source\nfile · URL · connector] --> EXTRACT[Extract\nPDF/HTML/MD/code → text + structure]
    EXTRACT --> CLEAN[Clean & normalize]
    CLEAN --> CHUNK[Chunk\nstructure-aware, overlap]
    CHUNK --> META[Attach metadata\nsource, ACL, timestamps, hash]
    META --> EMB[Embed\nrouted embedding model]
    EMB --> INDEX[(Index:\nvector + BM25/keyword)]
    META --> BLOB[(Object storage:\noriginal + extracted)]
```

- **Structure-aware chunking** (respect headings/code blocks/tables) with overlap;
  chunk size tuned per content type. Store parent-child links so retrieval can
  return a chunk but cite/expand its parent section.
- **Content hashing** for dedupe and incremental re-ingest; **versioning** so a
  document update doesn't orphan citations.
- **ACL at ingest**: every chunk carries tenant + document ACL; enforced at query.

### Retrieval (hybrid + re-rank + cite)

1. **Hybrid search**: dense vector similarity **and** sparse keyword (BM25),
   fused (e.g., reciprocal rank fusion). Pure-vector misses exact terms/IDs;
   pure-keyword misses paraphrase. Hybrid is the pragmatic default.
2. **Re-rank** top candidates with a cross-encoder / LLM re-ranker when quality
   matters and budget allows (routed like any model call).
3. **Context assembly**: pack top-K within a token budget, deduplicate,
   attach **citations** (source + location), and **boundary-tag** as untrusted
   external data before it enters the model.
4. **ACL filter** applied at query time — never retrieve across tenants or beyond
   the caller's document permissions.

### Advanced retrieval (staged, not all at MVP)

- MVP: hybrid + citations.
- V1: re-ranking, query rewriting/expansion, parent-document expansion.
- V2: GraphRAG / entity-linked retrieval for multi-hop questions; agentic
  retrieval (the Research Agent iterates: retrieve → read → refine query).

### RAG quality & evaluation

We treat retrieval quality as measurable, not vibes:
- **Offline eval set** per tenant/domain (question → expected sources/answer).
- Metrics: retrieval **recall@k / precision@k**, answer **faithfulness/
  groundedness** (is every claim supported by a citation?), and citation
  correctness. Wired into CI for the RAG path (see
  [Testing](07-reliability-and-quality.md)).

See [ADR-0007](../adr/0007-rag-hybrid-retrieval.md).

---

## 15. Database Strategy

### Principle: as few stores as possible, each earning its place

Every additional datastore is operational surface area (backup, HA, upgrades,
expertise). We start with **one primary database that does several jobs well**,
and split out specialized stores only when a real limit is hit.

### Recommended stores

| Store | Role | Why | When it enters |
|---|---|---|---|
| **PostgreSQL** | Primary system of record: users, tenants, sessions, messages, workflow state, cost, memory metadata, KB metadata, catalog | Battle-tested, transactional, JSONB flexibility, huge ecosystem, one thing to operate | MVP |
| **pgvector (in Postgres)** | Vector search for memory + KB embeddings | Avoids a second system at small/medium scale; transactional with the metadata it filters on | MVP |
| **Redis** | Cache (prompt/response, sessions, rate-limit counters), ephemeral locks, hot queues | Standard, fast, optional (degrade gracefully if absent) | MVP |
| **Object storage** (S3-compatible; local dir in local mode) | Original documents, extracted text, large tool/agent artifacts, exports | Cheap, durable, offloads blobs from DB | MVP |
| **Message broker** (NATS / Redis Streams → Kafka) | Durable Event Bus at scale | Extract from in-process bus when multi-node | V1 (multi-node) |
| **Dedicated vector DB** (e.g., Qdrant/Milvus) | High-scale/low-latency vector search | Only if pgvector becomes the bottleneck | V2 (conditional) |
| **Graph store** (Postgres/`age` or dedicated) | Entity/relationship memory, GraphRAG | Only when multi-hop reasoning demands it | V2 (conditional) |

See [ADR-0005](../adr/0005-postgres-pgvector-first-datastore.md).

### Multi-tenancy at the data layer

- **MVP/V1: shared database, tenant-scoped rows** with a mandatory `tenant_id` on
  every tenant-owned table, enforced by **row-level security (RLS)** and a
  repository layer that refuses queries lacking a tenant scope. Cheapest to
  operate; isolation enforced in the DB, not just app code.
- **V2 (enterprise): schema-per-tenant or database-per-tenant** for large/regulated
  tenants, selectable per tenant. The repository abstraction makes this a routing
  concern, not a rewrite.
- **Residency**: tenants can be pinned to a region/cell; the cell owns its data
  stores. See [Scalability](05-infrastructure.md#scalability-strategy).

### Schema & migration discipline

- **Migrations are versioned, forward-only, and reviewed**; every deploy runs
  them idempotently. Expand→migrate→contract for zero-downtime schema changes.
- **No cross-service foreign keys** across future service boundaries; reference by
  id and reconcile via events. (Keeps the "extract to a service" path open.)
- **Soft-delete + hard-delete**: soft-delete for recoverability/UX; a separate,
  audited hard-delete pipeline for privacy requests (see Privacy).
- **Time-series/analytics** (cost, usage) can move to a partitioned table or a
  columnar store (e.g., ClickHouse/Timescale) later; the Cost service's API hides
  the store.

### Backups & durability

- Point-in-time recovery on Postgres; periodic snapshots of object storage.
- Documented **RPO/RTO** per data class (workflow state RPO≈0 via outbox;
  operational data can tolerate more). Tested restores, not just backups.
