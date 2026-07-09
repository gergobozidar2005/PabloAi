# ADR-0026 — Canonical data model & tenancy conventions

**Status:** Accepted — extends [ADR-0005](0005-postgres-pgvector-first-datastore.md)
(which chose Postgres+pgvector); this fixes the *conventions*. Closes review M1/M4.

## Context
"Postgres is the system of record" had no concrete schema, key strategy, tenancy
enforcement, or migration/partition rules. Teams cannot build persistence, RLS, or
migrations from prose. Two specific hazards: cross-aggregate coupling (distributed-
monolith trap) and RLS-with-connection-pooling (a known cross-tenant-leak landmine).

## Decision
Adopt the conventions in [17 — Data Architecture](../architecture/17-data-architecture.md):
- **Aggregates with single ownership**; FKs **inside** an aggregate, references
  **by id across** aggregates (keeps the service-extraction path open — refines the
  no-FK guidance of review N2).
- **Prefixed ULID primary keys** (`ten_`, `gol_`, …); `tenant_id` on every
  tenant-owned row; OCC `version`; `created_at/updated_at`; soft-delete + a separate
  audited hard-delete/erasure pipeline; money in `Micros`.
- **Tenancy:** shared-DB + **row-level security**, with a **transaction-scoped
  `SET LOCAL app.tenant_id`** so it is safe under PgBouncer transaction pooling, and
  a repository guard refusing unscoped queries; schema-/database-per-tenant
  selectable per tenant.
- **Partition** high-volume time-series tables by day; **tenant-leading indexes**;
  **expand→migrate→contract** forward-only migrations; **embedding versioning** for
  re-embed migrations (closes M5).

## Consequences
- **Positive:** implementable schema; structural tenant isolation safe under
  pooling; clean retention via partition drops; future service split unblocked.
- **Negative:** discipline required (no cross-aggregate FKs; always set tenant
  scope); RLS adds a small per-query cost; ULIDs are 26-char text keys (acceptable).

## Alternatives considered
- **Cross-aggregate FKs for integrity:** rejected — blocks service extraction;
  integrity across aggregates handled by ids + events.
- **Session-level `SET` for RLS tenant:** rejected — breaks under transaction
  pooling (the leak landmine); transaction-scoped `SET LOCAL` is safe.
- **db-per-tenant for everyone:** rejected — operational cost unjustified pre-
  enterprise (kept as an option).
