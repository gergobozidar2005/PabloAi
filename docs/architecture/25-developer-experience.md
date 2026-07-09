# 25 — Developer Experience

**Phase 2 / M9.** Gives implementation teams a concrete way to work: repository
layout, local development, configuration, and the testing/debugging/release/
versioning workflows plus coding standards and contribution rules. Builds on
[Local-first parity §20](05-infrastructure.md#20-deployment-strategy),
[CI/CD §31](07-reliability-and-quality.md#cicd-recommendations-31), and the
contracts ([§12](12-core-contracts.md)).

---

## 25.1 Repository layout

A **single repository (monorepo)** matches the modular monolith
([ADR-0001](../adr/0001-modular-monolith-over-microservices.md)) and keeps the
contracts, their implementations, and tests together — extraction to a service
later is a build-target change, not a repo split.

```
/contracts        # the 5 core contracts (§12) as typed interfaces + JSON schemas — the narrow waist
/core             # orchestrator, planner, workflow engine, model router, context assembler
/agents           # first-party agents (planner, research, coding, …), each self-contained
/tools            # first-party tools + MCP client
/providers        # model provider adapters (openai, anthropic, ollama, …)
/memory           # session/working memory + long-term memory services
/knowledge        # ingestion + RAG
/platform         # iam, cost, observability, registry, notifications, scheduler
/api              # gateway + OpenAPI spec (source of truth, §18)
/events           # event schemas + registry (§19)
/prompts          # versioned prompt templates (§20) — first-class assets
/evals            # golden datasets + eval harness (§23)
/migrations       # versioned DB migrations (§17.11)
/deploy           # docker-compose (local), helm charts, terraform (IaC)
/docs             # this architecture set
/sdk              # public SDKs (extension authors) + conformance test kits
```

Module boundaries mirror the [aggregate/ownership map](17-data-architecture.md#171-domain-model--aggregate-boundaries);
a lint rule forbids cross-module imports of internals (only contracts/public APIs).

---

## 25.2 Local development

One-command local stack (local-first is a core requirement,
[ADR-0010](../adr/0010-local-first-and-cloud-parity.md)):

- `docker compose up` brings up Postgres+pgvector, Redis, object storage (local),
  the in-process bus, and the app; **Ollama** provides local models so a developer
  needs **no cloud keys** to run end-to-end.
- A **seed script** creates a dev tenant, user, API key, and sample KB docs.
- The same config schema as cloud (profiles differ only by which interface
  implementations are wired, [§20 deploy](05-infrastructure.md#20-deployment-strategy)).
- **Provider record/replay:** by default tests and local runs use recorded model
  responses ([§23.7](23-evaluation-framework.md#237-ci-quality-gates--release-gates))
  for determinism and zero cost; a flag enables live providers.

---

## 25.3 Environment configuration

- **12-factor:** all config via environment/secrets; nothing environment-specific
  baked into images.
- A **typed, validated config schema** (fail-fast on missing/invalid keys at
  startup); documented defaults for local.
- **Secrets** from the secrets manager (cloud) or local keychain (local); never in
  the repo; secret-scanning is a hard CI gate ([§26](26-security-completion.md)).
- Feature flags decouple deploy from release.

---

## 25.4 Testing workflow

Mirrors [Testing §30](07-reliability-and-quality.md#30-testing-strategy):
- `test:unit` (fast, majority), `test:contract` (conformance suites — any
  provider/tool/agent/memory impl must pass, [§12.10](12-core-contracts.md#1210-conformance-requirements)),
  `test:integration` (ephemeral datastores + **tenant-isolation assertions**),
  `test:e2e` (journeys, recorded providers), `eval` (quality/cost gates, [§23](23-evaluation-framework.md)).
- Coverage ratchet: ≥ 80% of core; PRs cannot lower it.
- Local `make test` runs the fast suites; nightly runs the heavy ones.

---

## 25.5 Debugging workflow

- **Trace-first debugging:** every goal has a `trace_id`; the trace + event stream
  (`correlation_id = goal_id`, [§19.4](19-event-catalog.md#194-correlation--causation-ids))
  reconstructs the full multi-agent run (step inputs, model, tokens, tool calls,
  retrieved docs) — the antidote to non-determinism (review R3).
- **Replay:** re-run a goal from its recorded events/inputs to reproduce a bug
  deterministically ([§19.7](19-event-catalog.md#197-replay-rules)).
- **Local model inspector:** view assembled prompts (with `promptTemplateId@ver`),
  context token breakdown, and routing decisions per step.

---

## 25.6 Documentation workflow

- **Docs-as-code:** architecture docs + ADRs live in `/docs`, reviewed in PRs; the
  OpenAPI + event schemas + prompt registry generate reference docs.
- A change that alters a contract/API/event **must** update the corresponding spec
  in the same PR (enforced by review checklist + the freeze policy, [§27](27-architecture-freeze.md)).
- ADRs are added for significant decisions; superseded ADRs are marked, never
  deleted.

---

## 25.7 Release & versioning workflow

- **Trunk-based, small PRs**, progressive delivery ([§31](07-reliability-and-quality.md#cicd-recommendations-31)):
  canary → rollout, auto-rollback on SLO/error-budget burn.
- **SemVer** for contracts/API/events/prompts/SDKs; breaking changes follow the
  freeze policy ([§27](27-architecture-freeze.md)).
- **Build once, promote** the same signed artifact staging→prod; migrations run
  expand→migrate→contract.
- Prompts and routing are **data** → instant repin/rollback without a redeploy.

---

## 25.8 Coding standards & contribution guide

- **Strict typing** everywhere ([ADR-0019](../adr/0019-primary-language-python.md)):
  type checker in CI as a hard gate.
- Formatter + linter enforced pre-merge; consistent module structure; public
  surfaces documented.
- **Definition of done:** tests + evals (if AI-affecting) + docs + security checks
  green; observability (traces/metrics/cost) wired for new hot paths; no new
  cross-aggregate coupling.
- **Contribution guide** (`CONTRIBUTING.md`, to be authored from this section):
  branch naming, PR template, review requirements, ADR process, how to add a
  provider/tool/agent via the SDK + conformance kit.
- **Extension authors** target the **public SDK** and must pass the conformance
  kits before publishing ([§27 Extension System](06-extensibility.md#27-extension-system)).
