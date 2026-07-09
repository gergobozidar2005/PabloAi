# 06 — Extensibility

Covers spec sections **26–28** (Plugin Architecture, Extension System, Model
Routing Strategy) plus the **Plugin & Agent Marketplace** capability (from Core
Capabilities; not a numbered deliverable — §31 is CI/CD, covered in doc 07).

---

## 26. Plugin Architecture

Extensibility is a top-level goal: adding a provider, tool, or agent **must not**
require modifying core. Everything extensible plugs into one of the stable
contracts from [System Architecture §7](02-system-architecture.md#the-three-fundamental-contracts-the-narrow-waist).

### Extension points (the only ways to extend core)

| Extension type | Implements contract | Example |
|---|---|---|
| **Tool plugin** | `Tool` | A "send email" tool, a Jira connector, a calculator |
| **Model provider plugin** | `ModelProvider` | A new LLM vendor |
| **Agent plugin** | `Agent` | A "SQL Analyst" agent (prompt + tools + model policy) |
| **Memory/store adapter** | `MemoryStore` / store interfaces | A different vector backend |
| **Connector / data source** | KB ingestion source | A Google Drive / Notion ingester |
| **Channel** | Notification/transport | A Slack/Teams delivery channel |

MCP is a *first-class* tool source: an MCP server is consumed through the same
`Tool` contract, so "install an MCP server" and "install a native tool plugin"
look identical to the rest of the system. See
[ADR-0002](../adr/0002-provider-tool-agent-plugin-contracts.md).

### Plugin lifecycle

```mermaid
flowchart LR
    AUTH[Author\nagainst public SDK] --> PKG[Package\nmanifest + code + schema]
    PKG --> PUB[Publish\nsign + version]
    PUB --> DISC[Discover\nregistry/marketplace]
    DISC --> INST[Install\ngrant scopes]
    INST --> RUN[Run\nsandboxed + metered]
    RUN --> UPG[Upgrade / deprecate\nSemVer]
```

### Plugin manifest (declared, not discovered at runtime)

Each plugin ships a **manifest** declaring: id, version, type, the contract
version it targets, **required scopes/permissions** (network hosts, filesystem,
which APIs), resource limits, config schema, and cost hints. Nothing a plugin
does is ambient — capabilities are what the manifest declares and the installer
grants. This is what makes third-party code safe to run.

### Isolation & trust tiers

| Tier | Trust | Runtime | Example |
|---|---|---|---|
| **Core** | Full | In-process | First-party tools/agents |
| **Verified** | Reviewed & signed | In-process or sandbox per manifest | Marketplace-approved |
| **Community/untrusted** | None | **Always sandboxed** (egress allow-list, FS jail, CPU/mem/time caps, no host access) | Anything a user installs |

Isolation mechanism scales with risk: in-process for trusted, WASM/subprocess for
moderate, container/microVM for untrusted or code-executing plugins. See
[ADR-0011](../adr/0011-sandboxed-untrusted-execution.md).

---

## 27. Extension System

Beyond individual plugins, the **extension system** is the machinery that makes
plugins discoverable, installable, versioned, and safe.

- **Registry** (system of record): what's installed for a tenant, versions,
  granted scopes, health, usage. Enables per-tenant enable/disable and rollback.
- **Public SDKs** (per language, starting with the platform's primary language +
  a thin one for the most popular ecosystem): typed helpers to implement each
  contract, a local test harness, and a validator that checks a manifest/plugin
  before publish.
- **Versioning & compatibility**: contracts are **SemVer**'d; a plugin declares
  the contract range it supports; the runtime refuses incompatible plugins with a
  clear error. Core guarantees backward compatibility within a major version.
- **Configuration & secrets**: plugins get config via schema-validated settings
  and secrets via the secrets broker (never raw env access in a sandbox).
- **Composability**: agents are themselves defined as extensions (prompt + tool
  set + model policy), so a "custom agent" (FR-10) is an extension, not a fork —
  the same path power-users and the marketplace use.

---

## 28. Model Routing Strategy

The Model Router is the component that keeps PabloAI **multi-model** in practice,
not just on paper. No business code names a provider; the Router decides per call.
See [ADR-0002](../adr/0002-provider-tool-agent-plugin-contracts.md) and
[ADR-0014](../adr/0014-cost-tracking-and-budget-enforcement.md).

### Inputs to a routing decision

- **Task requirements** (from the caller/agent): needed context length, tool/
  function-calling support, modality (text/vision/audio), quality tier,
  determinism, and any provider constraints (e.g., "local-only for PII").
- **Provider capabilities** (from each `ModelProvider.capabilities()`): context
  window, supported features, price, latency class, modality.
- **Live signals**: current latency, error rate, rate-limit headroom, and health
  per provider/model (from the Router's own telemetry + circuit breakers).
- **Policy**: tenant budget/quotas, approved-provider allow-lists, data-residency
  and privacy rules, and cost ceilings.

### Routing algorithm (policy-driven, layered)

```mermaid
flowchart TB
    REQ[Model request\n+ task requirements] --> FILT[1 · Filter\ncapability + policy eligible models]
    FILT --> SCORE[2 · Score\nweighted: cost · latency · quality · reliability]
    SCORE --> PICK[3 · Select best]
    PICK --> CALL[Call provider]
    CALL -->|error/timeout/limit| FB[4 · Failover\nnext eligible model]
    FB --> CALL
    CALL --> REC[Record cost, latency, outcome → feeds live signals]
```

1. **Filter** to models that *can* do the task and are *allowed* by policy.
2. **Score** the survivors with tenant-/task-configurable weights across cost,
   latency, quality (from an internal quality registry / eval results), and
   reliability.
3. **Select**; **failover** to the next candidate on error/timeout/rate-limit
   with capped retries and backoff.
4. **Learn**: outcomes update live reliability/latency signals (and, over time,
   quality estimates), so routing improves.

### Routing modes

- **Auto** (default): the algorithm decides.
- **Pinned**: caller/agent/tenant forces a specific model (reproducibility,
  compliance).
- **Tiered**: caller asks for a class ("cheap/balanced/best"); Router maps it.
- **Local-only / provider-restricted**: policy hard-limits eligible providers.

Model quality is not guessed — a **model quality registry** is populated by the
same eval harness used in CI, so "quality" in scoring is grounded in measured
results, refreshed as models change.

---

## Plugin & Agent Marketplaces (Core Capability)

The marketplaces are the long-term extensibility payoff (persona **Ravi**), and
are deliberately **deferred to V2** to avoid overengineering — but the seams
(contracts, manifest, registry, sandbox, metering) are built from V1 so the
marketplace is an addition, not a re-architecture.

### What they are

- **Plugin Marketplace**: discover/install tools, providers, connectors, channels.
- **Agent Marketplace**: discover/install/clone agents (and, later, whole
  workflows).

### Requirements the earlier architecture already satisfies

| Marketplace need | Already provided by |
|---|---|
| Safe execution of third-party code | Sandbox + trust tiers ([§26](#26-plugin-architecture)) |
| Least-privilege permissions | Manifest scopes + capability tokens |
| Discovery, install, versioning | Registry + Extension System ([§27](#27-extension-system)) |
| Usage & cost accounting (for billing) | Cost & Metering ([Infra §25](05-infrastructure.md#25-cost-optimization-strategy)) |
| Trust/quality signals | Signing, reviews, eval scores, ratings |

### Additional V2 machinery (marketplace-specific)

- **Submission & review pipeline**: static analysis, manifest validation,
  sandbox behavior test, signing.
- **Trust & safety**: ratings/reviews, verified-publisher badges, revocation/
  kill-switch for a malicious plugin across all tenants.
- **Monetization (Future)**: metered/subscription billing built on existing cost
  accounting; revenue share.

See [ADR-0015](../adr/0015-marketplace-deferred-but-seams-built.md).
