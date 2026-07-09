# 27 — Architecture Freeze & Governance

**Phase 2 / M11.** Declares what is **immutable** for the implementation team, what
may evolve, and the governance that controls change. This is the contract between
architecture and delivery: build on the frozen core with confidence; change it only
through the defined process.

---

## 27.1 What "frozen" means

A **frozen** element is a stable commitment: it will not change except through the
formal change process (§27.6), and never in a backward-incompatible way within a
major version. Teams may build on frozen elements without fear of churn. "Frozen"
is **not** "can never evolve" — it is "evolves only compatibly and deliberately."

---

## 27.2 Frozen ADRs (the immutable decisions)

All 30 ADRs are **Accepted** and frozen. The following are **foundational** — a
change would ripple across the platform and requires the highest approval (§27.6):

| ADR | Decision | Why load-bearing |
|---|---|---|
| 0001 | Modular monolith first | Deployment & module strategy |
| 0002 / 0024 | The 5 contracts + their conventions | The narrow waist — everything depends on it |
| 0003 | Event bus spine | Integration/observability/recovery substrate |
| 0004 | Hierarchical + blackboard agents | Multi-agent control model |
| 0005 / 0026 | Postgres+pgvector + data/tenancy conventions | System of record |
| 0009 / 0025 | Capability tokens; injection posture | The security boundary |
| 0011 | Sandboxed untrusted execution | Safety invariant |
| 0016 / 0023 | Durable workflows + effect ledger | Correctness of recovery |
| 0021 | Constrained generative planning | Central control component |
| 0022 | Working-memory consistency | Multi-agent correctness |

The remaining ADRs (0006–0008, 0010, 0012–0015, 0017–0020, 0027–0030) are frozen
but more locally scoped. The full list is the [ADR Index](../adr/README.md).

**The four invariants** ([Overview §4](01-overview.md#4-non-functional-requirements))
are frozen and are release gates: sandboxed untrusted execution; no cross-tenant
access; every model/tool call audited & cost-attributed; core never imports a
concrete provider/tool/agent.

---

## 27.3 Stable contracts

The five core contracts ([§12](12-core-contracts.md)) are **frozen public
interfaces** under SemVer ([ADR-0024](../adr/0024-core-contract-conventions.md)):
`ModelProvider`, `Tool`, `Agent`, `MemoryStore`, `EventBus`. Their shared
conventions (RequestContext, streaming, error taxonomy, deadlines, cancellation)
are frozen. Change = new MINOR (compatible) or MAJOR (breaking, new version with a
deprecation window). Conformance suites gate every implementation.

## 27.4 Stable APIs

The `/v1` REST + streaming surface ([§18](18-api-specification.md)) is frozen:
**no breaking change ships to `/v1` ever**; breaking changes go to `/v2` with a
≥6-month deprecation window. Additive changes are compatible; clients must ignore
unknown fields.

## 27.5 Stable events

The event envelope ([§19.1](19-event-catalog.md#191-envelope-every-event)) is
frozen. Per-type payloads evolve compatibly (`schema_ver`+1, additive) or via a
new event type; breaking an existing type in place is forbidden. Ownership is fixed
(one publisher per type). CI enforces schema compatibility & ownership.

---

## 27.6 Change approval process

```mermaid
flowchart LR
  P[Proposed change] --> C{Touches a frozen element?}
  C -->|No| N[Normal PR review + gates]
  C -->|Yes, compatible| A1[ADR update / new ADR\n+ arch-owner approval\n+ compat tests]
  C -->|Yes, breaking| A2[New ADR superseding old\n+ new major version\n+ deprecation plan\n+ arch-board sign-off]
  A1 --> REL[Release via gates §23/§26]
  A2 --> REL
```

- **Compatible change to a frozen element:** requires an ADR (new or update),
  architecture-owner approval, and passing compatibility + conformance tests.
- **Breaking change:** requires a **new ADR that supersedes** the old one (never
  edit an accepted ADR's decision), a **new major version**, a **deprecation plan**
  with window, and **architecture-board sign-off**. Foundational elements (§27.2)
  need the broadest sign-off.
- No frozen element changes without this trail — this is how a decade-long system
  avoids silent drift.

---

## 27.7 Version policy (summary)

| Element | Scheme | Compatible change | Breaking change |
|---|---|---|---|
| Contracts | SemVer per contract | MINOR (additive, ignore-unknown) | MAJOR + ≥2-MINOR/6-mo deprecation |
| REST API | major in path (`/v1`) | additive within `/v1` | new `/v2` + 6-mo sunset |
| Events | `schema_ver` per type | `schema_ver`+1 additive | new event type |
| Prompts | SemVer per template | new version (data) | new version + repin |
| DB schema | migration versions | expand→migrate→contract | never in one deploy |
| SDKs | SemVer | additive | MAJOR |

## 27.8 ADR governance

- ADRs are **immutable once Accepted**; change = a new superseding ADR (status
  `Superseded by ADR-NNNN`), preserving the reasoning trail.
- New significant decisions **must** be captured as ADRs before implementation.
- A lightweight **quarterly architecture review** checks ADRs against reality,
  re-prioritizes debt triggers ([§34](09-risks-and-technical-debt.md#34-technical-debt-strategy)),
  and confirms the freeze list is current.

---

## 27.9 Future evolution rules

The architecture is designed to evolve **at its seams, not its core**:
1. **Extend via contracts** (new providers/tools/agents/stores) — no core change.
2. **Split modules to services** only on measured need ([ADR-0001](../adr/0001-modular-monolith-over-microservices.md));
   the boundaries are already drawn.
3. **Swap infrastructure** (vector DB, broker, stores) behind existing interfaces
   on documented triggers ([§34 debt triggers](09-risks-and-technical-debt.md#34-technical-debt-strategy)).
4. **New capabilities** (voice/vision/learning) plug into the existing planes and
   contracts — the roadmap anticipates them ([§10 Roadmap](10-roadmap.md)) without
   pre-building machinery.
5. Every evolution respects the four invariants and the freeze process.

> **For the implementation team:** everything in §27.2–27.5 is a firm foundation —
> build on it directly. Everything else is either explicitly extensible (the seams)
> or explicitly deferred (the roadmap + open questions). You will not have to
> re-make an architectural decision that is frozen here.
