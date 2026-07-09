# ADR-0012 — Cell-based architecture for scale & residency

**Status:** Accepted

## Context
Beyond a single cluster, PabloAI must scale horizontally, keep tenant data in
specific regions (residency), and limit the blast radius of failures so one
incident doesn't take down all tenants. A single global deployment couples all
tenants' fate and complicates residency.

## Decision
Scale by **cells** — self-contained deployments, each serving a subset of tenants
with its own data stores. A thin **global router** maps a tenant to its cell.
Cells can be region-pinned for **data residency**. Within a cell, stateless
control-plane services and worker pools scale normally. This is a **V2 capability**;
the architecture (stateless services, tenant-scoped data, no cross-tenant coupling)
is built to support it from V1 without redesign.

## Consequences
- **Positive:** near-unlimited horizontal scale; per-region residency; fault
  isolation (one cell's outage is contained); simpler capacity planning per cell.
- **Positive:** aligns with the single-writer/tenant-scoped data rules already in
  place.
- **Negative:** cross-cell operations (a tenant moving, global analytics) need
  extra machinery; more deployments to operate. Deferred until scale demands it.

## Alternatives considered
- **Single global multi-tenant cluster:** rejected at scale — shared blast radius,
  hard residency, scaling ceiling.
- **Full per-tenant deployment for everyone:** rejected — operational cost
  unjustified except for specific enterprise tenants.
