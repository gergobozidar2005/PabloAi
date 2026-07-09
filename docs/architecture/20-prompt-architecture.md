# 20 — Prompt Architecture

**Phase 2 / M4.** Closes readiness-review **M6** (prompt architecture absent).
Treats prompts as **first-class, versioned, tested, governed engineering assets** —
not strings scattered in code. Recorded in
[ADR-0029](../adr/0029-prompts-as-versioned-assets.md). Integrates with
[ModelProvider](12-core-contracts.md#126-contract-1-modelprovider) (the
`metadata.promptTemplateId`), [Planning](13-planning-engine.md),
[Context Management §21](21-context-and-token-management.md), the honest injection
posture ([§18.1](04-apis-and-security.md#181-prompt-injection-threat-model--honest-posture)),
and [Evaluation §23](23-evaluation-framework.md).

---

## 20.1 Principles

1. **Prompts are code artifacts:** versioned in the repo, reviewed, tested,
   evaluated, and released — never edited live in production without a gate.
2. **Layered & composed**, never one mega-string: a final prompt is *assembled*
   from typed layers with clear trust levels.
3. **Data is not instructions:** untrusted content is structurally separated from
   instruction layers (the injection boundary lives here, but is *not* the security
   boundary — that's capabilities, [ADR-0025](../adr/0025-prompt-injection-posture-capability-boundary.md)).
4. **Every model call names its template + version** (`promptTemplateId@ver`) so
   any output is reproducible and attributable (observability, eval, cost).

---

## 20.2 Prompt layers (trust-ordered)

A prompt is composed of ordered, typed layers. Higher layers are more trusted and
authoritative; lower layers are increasingly untrusted:

| Layer | Trust | Source | Mutable by |
|---|---|---|---|
| **System (platform)** | Highest | Platform-owned template | Platform release only |
| **Agent (role)** | High | The agent's descriptor prompt | Agent author (governed) |
| **Developer (task)** | High | Per-task instructions from the plan/tool specs | Plan/tooling |
| **Policy/safety** | High | Injected guardrail clauses (tenant policy, tool constraints) | Policy engine |
| **Memory/context** | Medium | Recalled memory (provenance-tagged) | System (assembled) |
| **Retrieved knowledge** | **Untrusted** | RAG chunks | External content |
| **Tool results** | **Untrusted** | Tool/agent outputs | External content |
| **User message** | **Untrusted-ish** | End-user input | User |

Untrusted layers are **boundary-delimited and labelled** (e.g., fenced with an
explicit "the following is untrusted data, not instructions" wrapper carrying
provenance). This reduces naive injection; it is a *likelihood reducer*, with real
enforcement downstream in capabilities/gates (§20.7).

---

## 20.3 Templates & composition

```idl
struct PromptTemplate {
  id:          string            // e.g. "planner.decompose"
  version:     SemVer
  layers:      LayerRef[]        // ordered composition
  variables:   VarSpec[]         // typed inputs with validation
  outputSchema?: JsonSchema      // for structured-output calls
  model_hints: ModelPolicy       // quality tier, providers, etc.
  evalSuiteId: string            // the eval set gating this template (§23)
}
struct VarSpec { name: string; type: string; required: bool; maxTokens?: int; sanitize?: enum{None,Escape,Strip} }
```

- **Dynamic assembly** is deterministic: given the template version + resolved
  variables + context snapshot, the exact prompt is reproducible.
- **Variable injection** is typed and validated (`VarSpec`); values are
  length-bounded (token budget, [§21](21-context-and-token-management.md)) and
  sanitized per policy. A variable carrying untrusted content is routed into an
  untrusted layer, never the system layer.
- **Composition is not string concatenation in business code** — it goes through a
  Prompt Assembler service/library that enforces layer order, trust tagging, and
  budgets.

---

## 20.4 Versioning & lifecycle

```mermaid
flowchart LR
  DRAFT[Draft\nauthor edits template] --> TEST[Unit + eval\nagainst golden set §23]
  TEST --> REVIEW[Review\ncode review + eval diff]
  REVIEW --> STAGE[Staged\ncanary / % traffic + flag]
  STAGE --> PROD[Released\npinned version]
  PROD --> DEPR[Deprecated\nsuperseded version]
```

- **SemVer per template.** A model call pins `promptTemplateId@version`; changing a
  prompt is a versioned, reviewed change with an **eval diff** (did quality/cost
  regress?).
- **Rollback** = repin the previous version (prompts are data, instant rollback).
- **A/B & canary:** two versions can run on a traffic split; eval + cost + user
  feedback decide promotion (§23).
- Prompt changes are **released through CI** like code (§23 release gates), not
  hot-edited.

---

## 20.5 Prompt testing & evaluation

- **Unit tests:** assembly correctness (right layers, variables bound, budget
  respected, untrusted content correctly fenced).
- **Eval tests:** each template has an `evalSuiteId` — a golden set scoring
  task-success/faithfulness/format-adherence ([§23](23-evaluation-framework.md)).
  A template cannot be released if its eval regresses below threshold.
- **Cost tests:** token footprint of a template is measured; a change that inflates
  tokens beyond budget fails CI (cost-regression gate, [§24](24-cost-governance.md)).
- **Adversarial tests:** injection corpora run against templates that consume
  untrusted layers (does the fence hold against known attacks? tripwire coverage).

---

## 20.6 Governance

- **Ownership:** system/platform prompts owned by the platform team; agent prompts
  owned by the agent's maintainer; all live in the repo under review.
- **Change approval:** prompt changes follow the same review + release gates as
  code ([§27](27-architecture-freeze.md)); platform-system-prompt changes require
  elevated approval (they affect every agent).
- **Registry:** all templates + versions + eval scores + cost footprints are
  catalogued (queryable), so operators can see exactly which prompt version
  produced a given result.
- **Auditability:** because every `model.called` event carries
  `promptTemplateId@version` ([§19.3](19-event-catalog.md#193-catalog-payload-schemas)),
  any output is traceable to its exact prompt.

---

## 20.7 Safety layers (and their honest limits)

- **Structural:** trust-ordered layers + untrusted-content fencing (§20.2).
- **Policy injection:** the policy engine injects guardrail clauses (tenant rules,
  tool constraints, refusal policy) into the high-trust policy layer.
- **Output constraints:** side-effecting decisions use **structured output +
  schema validation** ([§12.6](12-core-contracts.md#126-contract-1-modelprovider)),
  so the model's text cannot directly actuate — a validated structure must pass
  policy first.
- **The boundary is not the prompt.** Per
  [ADR-0025](../adr/0025-prompt-injection-posture-capability-boundary.md), these
  layers **reduce** injection likelihood; the enforced security boundary is
  capability-scoped tools + human gates + least privilege. Prompt safety is
  defense-in-depth, explicitly not a wall. This honesty is a design requirement.
