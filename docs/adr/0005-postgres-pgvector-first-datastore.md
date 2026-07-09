# ADR-0005 — PostgreSQL + pgvector as the first datastore

**Status:** Accepted

## Context
The system needs relational/transactional state (users, tenants, sessions,
workflow state, cost, catalog) **and** vector search (memory + RAG embeddings).
Every additional datastore multiplies operational burden (HA, backups, upgrades,
expertise) and complicates the local-first single-node profile.

## Decision
Use **PostgreSQL** as the single primary system of record, with **pgvector** for
embeddings, **Redis** for caching, and **S3-compatible object storage** for
blobs. Introduce specialized stores (dedicated vector DB, graph store, columnar
analytics) **only when a measured limit is hit**, always behind the relevant
interface (`MemoryStore`/KB) so the swap is localized.

Multi-tenancy: **shared DB with `tenant_id` + row-level security** initially;
schema/db-per-tenant available later per tenant.

## Consequences
- **Positive:** one store to operate; transactional consistency between vectors
  and the metadata/ACLs that filter them; trivial local-first deploy; enormous
  ecosystem and hiring pool.
- **Positive:** JSONB gives schema flexibility where the domain is still fluid.
- **Negative:** pgvector has scale/latency ceilings vs. dedicated vector DBs;
  shared-DB tenancy is weaker isolation than db-per-tenant. Both have explicit
  triggers to upgrade (Tech Debt §34).

## Alternatives considered
- **Dedicated vector DB from day one:** rejected — premature second system; add on
  measured need (Risk R10).
- **NoSQL primary:** rejected — we need transactions (outbox, workflow state) and
  relational integrity.
- **db-per-tenant from the start:** rejected — operational cost unjustified before
  enterprise/regulated tenants.
