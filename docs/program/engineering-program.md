# PabloAI — Engineering Program (v1.1, corrected)

**Purpose:** transform the frozen architecture (docs 01–27, ADRs 0001–0030,
[Architecture Freeze §27](../architecture/27-architecture-freeze.md)) into an
executable delivery program: GitHub milestones, project structure, epics,
dependencies, critical path, Definition of Ready/Done, implementation order, and
delivery profiles.

**v1.1** applies the Delivery Program Correction Sprint: six confirmed defects
resolved, the full 92-issue graph machine-validated. See the
[Program Validation Report](program-validation-report.md).

**Ground rules:**
- **The architecture is frozen.** Nothing here introduces or changes an
  architectural decision. Every epic and issue traces to a spec section or ADR.
  A work item that would touch a frozen element must follow the
  [change-approval process §27.6](../architecture/27-architecture-freeze.md#276-change-approval-process)
  — it is *not* schedulable until that trail exists.
- Milestones reuse the frozen **M0–M9** gates from
  [Roadmap §36](../architecture/10-roadmap.md#36-milestones-definition-of-done-gates).
- Issue-level sequencing is a **documented delivery-level refinement** of the
  frozen Roadmap §37 order — see [§6](#6-implementation-order-waves) for the
  explicit deviation and its justification (DEFECT-3 correction).

## Program tooling (source of truth)

| Artifact | Role |
|---|---|
| [`mvp-issues.yaml`](mvp-issues.yaml) | **Canonical machine-readable manifest** — the only place issues are edited |
| [`mvp-issue-breakdown.md`](mvp-issue-breakdown.md) | **Generated** human view — never hand-edited |
| [`../../tools/program-validator.py`](../../tools/program-validator.py) | Delivery tooling (not product code): validates the graph, computes the critical path, regenerates the Markdown |

Change workflow: edit the YAML → `python3 tools/program-validator.py cp --write`
→ `gen-md` → `validate` (must PASS **V1–V16**) → commit. The validator enforces:
manifest + issue field **types**, unique IDs, no missing dependencies, **no
cycles**, no later-milestone dependencies, valid gate/exit issues, the
**milestone-exit reachability/coverage model**, size limits (XL banned),
non-empty testing/documentation/definition-of-done, no duplicate deps/labels,
spec anchors whose **file _and_ `#fragment` resolve** (GitHub-compatible heading
slugs), **size-weight single-source-of-truth**, no accidental empty epics,
computed critical-path flags, and byte-exact Markdown/manifest sync — so counts
and fragments can never drift again. Clean-environment commands and the
fixture-based validator self-tests are documented in
[`tools/README.md`](../../tools/README.md).

---

## 1. GitHub Milestones

Create these ten milestones verbatim. **MVP = M0–M3.** V1 = M4–M7. V2 = M8–M9.
Only M0–M3 are populated with issues (per the roadmap's "build for the next
quarter" principle); M4+ epics are placeholders broken down at MVP exit.

| Milestone | Title | Exit criteria (Definition of Done gate, from §36) |
|---|---|---|
| **M0** | Foundations | Repo + CI live; the 5 contracts defined **with conformance suites**; local `docker compose` stack boots with seed data and no cloud keys |
| **M1** | Single-agent slice | **One goal runs end-to-end through one agent** with **streaming, tracing, and cost recorded**; synthetic probe green |
| **M2** | Routing & multi-provider | ≥3 providers (Anthropic, OpenAI, Ollama) behind the contract; policy routing + failover pass conformance **and chaos tests** |
| **M3** | Multi-agent (MVP exit) | Planner decomposes to a validated DAG; Research + Coding agents execute; agent-as-tool works within loop/budget guards; **all four invariants green** |
| M4 | Memory & RAG | Long-term memory recall + hybrid RAG with citations pass eval thresholds (§23.6) |
| M5 | Safe execution | Code & browser sandboxes + **egress broker** pass security/red-team tests; capability tokens enforced end-to-end |
| M6 | Multi-tenant & governance | Isolation tests green at scale; audit log, export/hard-delete, budgets live |
| M7 | Durable workflows | Kill-a-worker-mid-step resumes correctly (effect ledger full); scheduled workflow runs |
| M8 | Scale (cells) | Two-cell deploy with tenant routing + residency; load test at §16 targets |
| M9 | Extensibility & marketplace | Third-party plugin authored via SDK, published, installed, run sandboxed & metered |

**DEFECT-2 correction:** M1 now genuinely satisfies its frozen gate. The former
plan ran an "agent-less turn" at M1 and deferred the Agent Runtime to M2, which
did not meet "through one agent." The runtime was split: **EP-10.1 (minimal agent
runtime)** and **EP-10.2 (Assistant agent v0 — a real, tool-less `Agent`
implementation)** are now **M1**, and the orchestrator (EP-09.5) dispatches to
them. Tool-calling, delegation, and the FR-6 agents (Research, Coding) remain
M2/M3 as EP-10.3–10.6. The frozen exit criterion is unchanged and now literally
reachable: `POST /v1/goals → orchestrator → Assistant agent → router → provider`,
streamed over SSE, traced, and cost-recorded.

**Invariant gates apply to every milestone**
([Overview §4](../architecture/01-overview.md#4-non-functional-requirements)):
sandboxed untrusted execution, zero cross-tenant access, every model/tool call
audited & cost-attributed, core never imports a concrete provider/tool/agent.
A milestone cannot close with an invariant red — no exceptions.

---

## 2. GitHub Projects structure

One **Project (v2)**: **"PabloAI Delivery"** — a single source of truth across
milestones (multiple projects fragment the dependency picture).

### Custom fields

| Field | Type | Values |
|---|---|---|
| `Status` | single-select | Backlog · Ready · In Progress · In Review · Blocked · Done |
| `Epic` | single-select | EP-01 … EP-15 (+V1 placeholders EP-16 … EP-23) |
| `Milestone` | milestone | M0–M9 |
| `Area` | single-select | contracts · core · agents · tools · providers · memory · knowledge · platform · api · events · prompts · evals · deploy · docs *(mirrors the monorepo layout, [§25.1](../architecture/25-developer-experience.md#251-repository-layout))* |
| `Size` | single-select | XS (≤½d) · S (1d) · M (2–3d) · L (1wk; session plan required) — **XL banned by the validator** |
| `Priority` | single-select | **P0 = live emergency/blocker only** · P1 = milestone-required (default) · P2 = milestone-flexible |
| `Risk` | single-select | low · medium · high (high ⇒ spike or session plan first) |
| `CP` | checkbox | on the **computed** critical path (§5) — set from the manifest, not by hand |

*(v1.1 change: `Priority` no longer aliases the critical path — CP is a computed
graph property carried in its own field; priority expresses scheduling intent.)*

### Views

1. **Board** — by `Status`, filtered to current milestone (the working view).
2. **Table by Epic** — grouped by `Epic`, sorted by dependency order (planning).
3. **Roadmap** — items by `Milestone` (stakeholder view; sequence, not dates).
4. **Critical Path** — filter `CP = true` (the "is the milestone on track?" view).
5. **Blocked** — filter `Status = Blocked` (unblocking is the TPM's first daily job).

### Automation & labels

- Item added → `Status: Backlog`; PR linked → `In Review`; PR merged → `Done`.
- Labels: `epic:EP-NN`, `area:*`, `type:feat|test|infra|docs|spike`,
  `mvp`, `invariant` (touches one of the four invariants → mandatory security
  review), `frozen-element` (touches §27.2–27.5 → change-approval process
  required).

---

## 3. Epics

Every epic names its **spec anchor** — the frozen source it implements. MVP epics
(EP-01–EP-15) are fully broken down in the manifest; V1 epics (EP-16+) are
placeholders. *(Counts below are reproduced from the validated manifest — the
generated breakdown's summary table is the authoritative copy.)*

| Epic | Name | Spec anchor | Milestones | Issues |
|---|---|---|---|---|
| **EP-01** | Foundations & Developer Experience | §25, §31 CI/CD | M0 | 6 |
| **EP-02** | Core Contracts & Conformance | §12, ADR-0024 | M0 | 7 |
| **EP-03** | Event Spine | §19, ADR-0003/0028 | M0–M1 | 5 |
| **EP-04** | Data & Tenancy | §17, ADR-0026 | M0–M1 | 6 |
| **EP-05** | IAM & Authorization | doc 04 §17, ADR-0009 | M1–M3 | 6 |
| **EP-06** | API Gateway & Streaming | §18, ADR-0027 | M1 | 7 |
| **EP-07** | Model Providers & Router | §12.6, §28, ADR-0014 | M1–M2 | 8 |
| **EP-08** | Prompt & Context Assemblers | §20–21, ADR-0029 | M1–M2 | 6 |
| **EP-09** | Orchestrator, Session & Working Memory | §14, ADR-0022 | M1 | 6 |
| **EP-10** | Agent Runtime & First Agents | §12.8, §10 | M1–M3 | 7 |
| **EP-11** | Planning Engine | §13, ADR-0021 | M3 | 7 |
| **EP-12** | Tools, MCP & Effect Ledger (minimal) | §12.7, §15, ADR-0023 | M3 | 7 |
| **EP-13** | Cost & Metering | §24, ADR-0014 | M1–M3 | 4 |
| **EP-14** | Observability | doc 05, ADR-0013 | M1–M2 | 5 |
| **EP-15** | Evals & Quality Gates | §23, ADR-0017 | M2–M3 | 6 |
| EP-16 | Long-term Memory & Consolidation | doc 03 §13, ADR-0006 | M4 | V1 |
| EP-17 | Knowledge & RAG | doc 03 §14, ADR-0007 | M4 | V1 |
| EP-18 | Sandboxes & Egress Broker | ADR-0011, §18.2 | M5 | V1 |
| EP-19 | Durable Workflows & Scheduler | ADR-0016, §15 full | M7 | V1 |
| EP-20 | Broker Extraction (NATS) & Multi-node | ADR-0003 | M7 | V1 |
| EP-21 | Plugin SDK & Registry | doc 06 §26–27 | M9 | V2 |
| EP-22 | Operational Readiness (SLOs, DR drills) | doc 22 | M6+ | V1 |
| EP-23 | Security Completion (KMS, supply chain) | §26, ADR-0030 | M5–M6 | V1 |

**MVP total: 93 issues** — M0: 20 · M1: 31 · M2: 16 · M3: 26 (validated counts; includes the EP-12.7 delivery amendment).

**v1.1 structural changes (DEFECT-1/-2 corrections):**
- **EP-05.4 split** — the old issue depended on the tool runtime (EP-12.1) while
  EP-12.1 depended on it: a cycle. Now: **EP-05.4** is the standalone
  capability-token *library* (mint/verify, no runtime dependency) and the new
  **EP-05.6** is the end-to-end enforcement + adversarial test, depending on both
  the library and the tool runtime. The graph is acyclic (machine-verified).
- **EP-10 restructured 5 → 7 issues** — minimal runtime (10.1) + Assistant agent
  v0 (10.2) moved to **M1**; tool-calling loop (10.3) is M3 (it needs the tool
  runtime, which is M3); Research (10.4), Coding (10.5), conformance (10.6) M3;
  worker pool (10.7) M2.

Note on the effect ledger: the *full* ledger + reconciliation belongs to M7
(EP-19), but the **minimal two-phase guard** ships in MVP (EP-12.4) because the
Tool conformance suite ([§12.10](../architecture/12-core-contracts.md#1210-conformance-requirements))
requires `Effectful` dedupe from day one. This mirrors the spec, not a new
decision. Likewise, **EP-10.2 (Assistant agent v0)** is delivery scaffolding
required by the frozen M1 gate itself, not a new architectural agent — the FR-6
roster (Planner, Research, Coding) is unchanged and lands in M3.

---

## 4. Dependency graph

Epic-level view. **The issue-level graph in
[`mvp-issues.yaml`](mvp-issues.yaml) is the authoritative, machine-validated,
acyclic graph** — an epic-level rollup can show apparent two-way links (e.g.,
EP-09.2 → EP-10.1 → EP-09.5 interleaves EP-09 and EP-10) that are acyclic at
issue granularity.

```mermaid
flowchart TB
    EP01[EP-01 Foundations & DevEx] --> EP02[EP-02 Contracts & Conformance]
    EP02 --> EP03[EP-03 Event Spine]
    EP02 --> EP04[EP-04 Data & Tenancy]
    EP04 --> EP05[EP-05 IAM & AuthZ]
    EP03 --> EP09[EP-09 Orchestrator/Session/WM]
    EP04 --> EP09
    EP02 --> EP07[EP-07 Providers & Router]
    EP05 --> EP06[EP-06 API & Streaming]
    EP02 --> EP08[EP-08 Prompt/Context Assemblers]
    EP07 --> EP10[EP-10 Agent Runtime & Agents]
    EP08 --> EP10
    EP09 <--> EP10
    EP10 --> EP06
    EP02 --> EP12[EP-12 Tools/MCP/Ledger-min]
    EP05 --> EP12
    EP10 --> EP11[EP-11 Planning Engine]
    EP12 --> EP11
    EP12 --> EP10
    EP03 --> EP13[EP-13 Cost & Metering]
    EP07 --> EP13
    EP03 --> EP14[EP-14 Observability]
    EP07 --> EP15[EP-15 Evals & Gates]
    EP08 --> EP15
    EP11 --> M3exit((M3 — MVP exit))
    EP13 --> M3exit
    EP14 --> M3exit
    EP15 --> M3exit
```

Structural rules the graph encodes:
- **Nothing precedes contracts** (EP-02): every other epic implements or consumes
  them (the narrow waist, ADR-0002/0024).
- **State before user data**: data/tenancy (EP-04) precedes anything that
  persists — required by Roadmap §37's own rule 5 (see §6).
- **Tools before Planner** (EP-12 → EP-11): the Planner plans *over* the
  tool/agent catalog (§13.3); it cannot be validated against an empty catalog.
- **A real agent inside M1** (EP-10.1/10.2): required by the frozen M1 gate
  (DEFECT-2).
- **Cross-cutting epics (EP-13/14/15) start early and never finish** — they
  attach acceptance criteria to every milestone rather than being a phase.

---

## 5. Critical path

**Exact definition (v1.1.1).** The validator builds **one synthetic exit node per
milestone**, depending on that milestone's *terminal* issues — the in-milestone
sinks (issues no other same-milestone issue depends on), minus any `non_gating`
issue; an explicit `milestone_exit_dependencies` list overrides the auto-derived
set. Each issue carries a weight = `size_weights_days[size]` (the manifest is the
single source of truth: XS 0.5, S 1, M 2.5, L 5 days). The **critical path is the
union, over every milestone-exit node, of all issues lying on a maximum-weight
dependency path terminating at that node** (exit nodes contribute 0 weight). This
anchors the CP to *milestone completion*, not to a hand-picked subset.

**Computed result: 21 of 93 issues** carry the `CP` flag (recomputed after the
milestone-exit model replaced the previous gate-issue anchoring — the count is
**not** the earlier 45). The manifest flags are authoritative and `validate`
(V12) fails if they drift from the graph; regenerate with
`program-validator.py cp --write`.

Heaviest chain (longest pole, ≈34.5 ideal-days, from the validator):

```
EP-01.1 → EP-02.1 → EP-02.5 → EP-02.6 → EP-07.1 → EP-07.4
        → EP-10.1 → EP-10.3 → EP-11.5 → EP-11.6 → EP-11.7   (M3 exit)
```

The full 21-issue set spans the M1 trunk (…→EP-06.4), the router/agent spine, and
the planning-engine tail; print it with `program-validator.py cp`.

**Watch items** (novel components on the path, per the Phase-2 validation RES-5):
the context assembler (EP-08.3, on the CP) and its high-risk predecessor the
prompt assembler (EP-08.2), the OCC blackboard (EP-09.2, on the CP), the router
core (EP-07.4, on the CP), and the agent runtime (EP-10.1, on the CP). Under the
Solo + AI profile (§9)
these get a session plan before implementation. **Off-path lanes** that can
proceed while a CP item is in review: EP-14 observability, EP-13 cost, EP-04.5–6,
EP-06.5–6, EP-15 datasets.

---

## 6. Implementation order (waves)

Waves map 1:1 to milestones; a wave *starts* when its critical-path predecessor
is demo-able, not perfect.

| Wave | Milestone | Issues | Exit demo |
|---|---|---|---|
| **W1** | M0 | 20 | Compose stack boots (infra checks only — DEFECT-4); conformance suites run against stubs; outbox round-trips an event atomically |
| **W2** | M1 | 31 | **A real goal streams end-to-end through the Assistant agent** (runtime → router → Anthropic) with trace + cost recorded — the frozen M1 gate, literally |
| **W3** | M2 | 16 | Kill a provider mid-stream → automatic failover across 3 providers; routing modes demonstrable; eval gate blocks a seeded regression |
| **W4** | M3 | 25 | Journey J1 ("research and summarize") runs: Planner → validated DAG → Research + Coding agents → tools → budget-capped, streamed, fully traced; all four invariants green |

### DEFECT-3 — implementation order is a documented refinement, not "verbatim"

The v1.0 program claimed to follow Roadmap §37 *verbatim* while actually moving
Data/Tenancy (EP-04) earlier than §37's ordinal position. That was an
inconsistency of **claim**, not of engineering. We resolve it by telling the
truth: the issue-level order is a **delivery-level refinement** of §37, required
by concrete dependencies, and it does not violate any §37 *rule*.

| Roadmap §37 step (frozen) | This program | Why the refinement is required |
|---|---|---|
| 1 Contracts + skeleton | W1 (EP-01/02) — same | — |
| 2 Single-agent hot path | W2 (EP-06/07/09/10) | unchanged intent |
| 5 Persistence & tenancy | **pulled into W1/W2 (EP-04 at M0–M1)** | The outbox (EP-03.3), seed (EP-01.5), sessions (EP-09.1) and working memory (EP-09.2) **cannot exist without the schema + RLS**. §37 step 5 is an *epic-ordinal*; its own **rule 5 ("persistence/tenancy before user data")** actually *demands* EP-04 land before any user data — which is exactly what we do. |
| 3 Router · 4 Tools/MCP · 6 Memory/RAG · … | preserved in relative order (router W2, tools W4, memory/RAG deferred to M4) | §37 relative order intact |

So §37's **rules** are all honored; only the *linear numbering* is refined for
buildability. The program no longer claims "verbatim." No architectural decision
changes.

---

## 7. Definition of Ready (DoR)

An issue may move `Backlog → Ready` only when **all** hold (the validator checks
the mechanical ones; the TPM checks the rest):

1. **Spec-anchored** — `spec_anchors` cite an existing section/ADR (validator V9).
   An issue that cannot cite its spec is mis-scoped or needs the §27.6 freeze
   process; either way it is *not ready*.
2. **Testable acceptance criteria** — ≥1 criterion phrased as observable behaviour
   (conformance case, integration assertion, eval threshold); validator V8 checks
   presence, the TPM checks quality.
3. **Contract impact stated** — touches a frozen element? Then `frozen-element`
   label + the §27.6 trail exists *before* scheduling.
4. **Test/eval impact stated** — `testing_requirements` names the suites it adds
   or must keep green.
5. **Dependencies resolved or explicitly accepted** — every `dependencies` entry is
   Done, or the owner accepts working behind an interface stub.
6. **Sized XS–L** — `L` carries a session plan (§9); `XL` is rejected by the
   validator (V7). Unsized is unschedulable.
7. **Security/privacy screen** — `invariant`-labelled issues have a named reviewer
   before work starts.

## 8. Definition of Done (DoD) — the global DoD every issue references

An issue may move to `Done` only when **all** hold (operationalizes
[§25.8](../architecture/25-developer-experience.md#258-coding-standards--contribution-guide)):

1. Acceptance criteria demonstrably met (test or recorded demo linked in the PR).
2. **Tests:** unit + affected conformance/integration suites green; coverage
   ratchet not lowered.
3. **Evals:** if AI-affecting (prompt/model/routing/retrieval), the CI eval gate
   and **cost-regression gate** pass (§23.7).
4. **Four invariants green** — isolation, sandbox, audit/cost-attribution, and
   no-vendor-imports checks pass in CI.
5. **Observability wired** — new hot paths emit traces, metrics, cost events, and
   catalogued events (§19); no P1 data in logs (scrub test).
6. **Docs current** — contract/API/event/prompt changes update the corresponding
   spec *in the same PR* (§25.6); ADR added/superseded if a decision was made.
7. Reviewed and merged to trunk behind a feature flag if user-visible; migrations
   follow expand→migrate→contract.
8. No new cross-aggregate coupling (module-boundary lint green).

---

## 9. Delivery Profile A — Solo + AI (primary)

**This is the real delivery setup and the primary profile.** The 4–5-engineer
profile (§10) is retained only as a secondary sizing reference.

### Roster & responsibilities

| Role | Who | Responsibility | Must NOT |
|---|---|---|---|
| **Project Owner** | one human | Approves milestone entry/exit; owns scope; final say on any `frozen-element` change; merges | — |
| **Architecture escalation/review** | Claude Opus | Reviews any proposed frozen-element change; adjudicates spec ambiguity; approves ADR supersessions | Write feature code |
| **Technical Program Manager** | Fable | Maintains the manifest + validator; sequences issues; enforces WIP/DoR/DoD; runs milestone checkpoints; writes issue bodies | Change architecture |
| **Implementation engineer** | Claude Sonnet 5 | Implements exactly one Ready issue at a time against its AC; writes tests; opens the PR | Start un-Ready work; touch frozen elements; exceed issue scope |
| **Independent review & test** | separate AI pass | Reviews the PR against AC + DoD; runs conformance/eval/security gates; adversarial testing | Approve its own implementation |

### WIP & flow limits (hard)

- **WIP = 1**: exactly **one implementation issue In Progress** at any time.
- **Review = max 1**: at most **one issue In Review**. If an issue is In Review,
  the engineer may *start* the next Ready issue only if it is **not** blocked by
  the one in review; otherwise flow stops until review clears.
- **No batching** of unrelated issues into one PR (one issue ⇒ one PR).
- A `Blocked` issue returns to the top of the TPM's queue; unblocking precedes new
  work.

### Task-session sizing (matches issue Size)

The unit of work is a **focused implementation session** (one Sonnet 5 context):

| Size | Session budget | Rule |
|---|---|---|
| XS/S | 1 session | implement + tests + PR in one pass |
| M | 1–2 sessions | may split "implement" and "harden/tests" |
| L | **session plan required before Ready** | TPM decomposes into an ordered checklist of session-sized steps in the issue body; each step ends green |
| XL | **banned** | validator rejects; must be re-split in the manifest |

High-`risk` issues (esp. the §5 watch items) get a **spike session first**
(labelled `type:spike`, timeboxed) to de-risk before the implementation session.

### Escalation rules

1. **Spec ambiguity** → engineer stops, TPM frames the question, **Opus** rules;
   the resolution is recorded (issue comment; ADR only if it's a real decision).
2. **A required change touches a frozen element** → **stop**; TPM opens a §27.6
   change request; Opus + Owner must approve *before* any code. No frozen-element
   edits inside a feature PR, ever.
3. **Repeated CI/eval-gate failure (3×)** on the same issue → escalate to Opus for
   design review rather than forcing the fix.
4. **Blocked > one session** → TPM re-sequences; never work around a block by
   violating a dependency.

### Architecture-change rules (restated for this profile)

- The architecture is **frozen**. Sonnet 5 implements to spec; it does not design.
- Any deviation discovered as necessary during implementation is an **escalation
  (rule 2)**, not a unilateral change — the program contains **zero** issues that
  modify a frozen decision, and that property is maintained.

### Milestone planning without false calendar promises

- Milestones are sequenced by **dependency and gate**, **not dates**. The program
  publishes **no calendar deadlines** (a solo+AI cadence is too variable to
  promise dates honestly).
- Progress is measured by **issues Done / milestone** and **CP issues Done / CP
  total**, both read from the board.
- The size-weighted critical path (M3 ≈ 34.5 serialized "ideal days" at §5) is a
  **relative sizing signal**, not a delivery date.

### Checkpoints (mandatory gate reviews)

A checkpoint is a formal Owner+TPM(+Opus for exit) review at each milestone
boundary. **The next milestone's issues are not created until the checkpoint
passes** (ties into §11).

| After | Checkpoint asserts |
|---|---|
| **M0** | Contracts + conformance suites exist and pass; local stack boots (infra); CI gates live; **manifest re-validates**; M1 issues reviewed for readiness |
| **M1** | The frozen M1 gate is *literally demonstrated* (real agent, streamed, traced, cost-recorded); invariants green; M2 issues created |
| **M2** | 3 providers + routing + failover under chaos; eval + cost gates blocking; M3 issues created |
| **M3 (MVP exit)** | Planner→DAG→Research+Coding+agent-as-tool within guards; **all four invariants green**; full conformance + adversarial suites pass; V1 (M4) breakdown begins |

---

## 10. Delivery Profile B — 4–5 engineers (secondary reference)

Retained from v1.0 as a sizing reference only. With WIP≈4–5, the off-path lanes in
§5 parallelize: contracts/data/event-spine (2 engineers) while providers/router
and API/streaming proceed (2 engineers), cross-cutting (cost/obs/evals) folded into
each PR's DoD. Rough capacity: ~93 issues × ~2.4 ideal-days ≈ **~220 ideal-days ≈
one quarter for 4–5 engineers** — the roadmap's "foundation quarter." **Under the
primary Solo + AI profile, throughput is WIP-bound, not headcount-bound; use
issues-Done velocity, not this estimate, for forecasting.**

---

## 11. GitHub creation strategy (progressive — adopt it)

**Recommendation: adopt progressive, milestone-gated creation.** Do **not** create
all 93 issues up front.

**Rationale.** (a) Under WIP=1 the engineer consumes issues slowly; a 93-issue
backlog is noise that goes stale as learnings from M0/M1 refine later issues.
(b) M1–M3 issue details legitimately sharpen after each checkpoint (e.g., the
exact agent-runtime seams are clearer once M0's contracts are real). (c) The
manifest is the durable backlog; GitHub issues are the *working set*. (d) It keeps
the board honest — open issues map to reachable work.

**Sequence:**
1. **Now:** create labels, milestones **M0–M3**, and the Project v2 with its
   fields/views (§2). *(Requires the GitHub UI or `gh`/API for Projects v2 —
   see the note below.)*
2. **Create only the 20 validated M0 issues** from the manifest.
3. **Keep M1–M3 in `mvp-issues.yaml`** (already validated) — not yet as GitHub
   issues.
4. **After each milestone checkpoint (§9) passes**, re-run `validate`, then create
   the next milestone's issues. Re-validation catches any refinement drift before
   issues are minted.

**Tooling note.** Issues + labels can be created via the GitHub MCP tools in this
environment. **Milestones and Projects v2 boards are not creatable with the
available MCP tools** — the Owner creates those in the UI (or via `gh`), then the
TPM attaches `milestone:M0…M3` labels the manifest already carries. This is a
one-time manual setup, called out honestly rather than assumed automatable.

---

## 12. Program-level delivery risks (not architecture)

| Risk | Mitigation in this program |
|---|---|
| Critical-path novel components (assemblers, blackboard, router, runtime) slip | §5 watch list; spike-session-first for high-risk; strongest attention under WIP=1 |
| Conformance suites treated as "later" | M0 exit criteria; nothing merges a provider/tool/agent without them |
| Cross-cutting epics starved | DoD items 3–5 make them unskippable per-PR |
| Scope creep past MVP | Only M0–M3 in the manifest; progressive creation; M4+ needs a checkpoint |
| Freeze erosion under delivery pressure | **Process** guardrails: `frozen-element` label + §27.6 change-approval + escalation rule 2 + DoD review. No validator rule proves an issue won't touch frozen files — this is reviewer-enforced, not machine-enforced (validation report §6). |
| Count/graph drift | The validator (unique IDs, cycles, milestone order, CP, Markdown sync) blocks drift in CI |
| Solo+AI context loss between sessions | Every issue is self-contained with AC + spec anchors + DoD; the manifest, not chat memory, is the source of truth |

---

*End of program. Issue detail lives in the validated
[manifest](mvp-issues.yaml); the [generated breakdown](mvp-issue-breakdown.md) is
its human view; the [validation report](program-validation-report.md) records the
gate results.*