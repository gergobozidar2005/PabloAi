# PabloAI — Delivery Program Validation Report (v1.1)

Records the Delivery Program Correction & Materialization Sprint: the six confirmed
defects, the full 92-issue audit, and the machine-validation gate results.
Architecture and ADRs were **not** modified.

Reproduce every result:

```
python3 tools/program-validator.py validate     # V1–V11, exit 0 on pass
python3 tools/program-validator.py cp            # print the computed critical path
python3 tools/program-validator.py gen-md --check # confirm Markdown ⇄ manifest sync
```

---

## 1. Confirmed defects — resolutions

### DEFECT-1 — circular dependency (EP-05.4 ⇄ EP-12.1) — RESOLVED
Split the former capability-token issue into two, separating primitives from
integration:
- **EP-05.4** — capability-token **library** (mint/verify), **no** tool-runtime
  dependency. Deps: EP-05.2.
- **EP-05.6** — end-to-end enforcement + adversarial test. Deps: EP-05.4, EP-12.1.
- **EP-12.1** (tool runtime) now depends on EP-05.4 (the library) only.

Chain is now `EP-05.2 → EP-05.4 → EP-12.1 → EP-05.6` — acyclic. Verifier V4
(Kahn topological sort) reports **0 cycles**.

### DEFECT-2 — M1 exit-criterion mismatch — RESOLVED
The frozen M1 gate requires "one goal end-to-end **through one agent**." v1.0
placed the Agent Runtime in M2 and demoed an "agent-less turn." Correction:
- **EP-10.1** minimal agent runtime → **M1**.
- **EP-10.2** Assistant agent v0 (a real, tool-less `Agent`) → **M1**, and a
  declared **M1 gate issue**.
- **EP-09.5** orchestrator now *dispatches to the agent runtime*, not a bare model
  call.
- Tool-calling loop (**EP-10.3**), Research (**EP-10.4**), Coding (**EP-10.5**),
  agent conformance (**EP-10.6**) remain M3; worker pool (**EP-10.7**) M2.

The frozen criterion is unchanged; the M1 path `POST /v1/goals → orchestrator →
Assistant agent → router → provider`, SSE-streamed/traced/cost-recorded, is now
literally reachable. Verifier V6 confirms EP-10.2 exists and sits in M1.

### DEFECT-3 — implementation-order claim — RESOLVED (documented refinement)
v1.0 claimed §37 "verbatim" while moving Data/Tenancy earlier. This was a false
*claim*, not a bad order: Roadmap §37's own **rule 5** ("persistence/tenancy before
user data") *requires* EP-04 before any persisted user data. The program now states
it is a **delivery-level refinement** of §37, honoring all §37 *rules* while
refining the linear numbering, with an explicit deviation table
([engineering-program.md §6](engineering-program.md#defect-3--implementation-order-is-a-documented-refinement-not-verbatim)).
No architecture changed.

### DEFECT-4 — M0 bootstrap acceptance criteria — RESOLVED
EP-01.3 required `/v1/healthz` and an Ollama *generation* before the gateway or a
provider existed. Split by layer, each achievable from its own declared deps:
- **EP-01.3** — infrastructure only: `pg_isready` + pgvector extension query,
  Redis PING, blob mount, **Ollama direct `/api/tags` smoke test (no app code)**.
- **EP-06.2** — application `/v1/healthz` + `/v1/readyz` (deps: auth).
- **EP-07.3** — first real Ollama **generation** through `ModelProvider`
  conformance (deps: EP-02.6, EP-01.3).

Verifier V5 confirms no criterion depends on an unbuilt component.

### DEFECT-5 — delivery profile mismatch — RESOLVED
Added **Delivery Profile A — Solo + AI (primary)**
([engineering-program.md §9](engineering-program.md#9-delivery-profile-a--solo--ai-primary)):
WIP=1, max 1 in review, role responsibilities (Owner / Opus architecture review /
Fable TPM / Sonnet 5 implementation / independent AI review), escalation rules,
architecture-change rules, task-session sizing (L needs a session plan, XL banned),
milestone planning **without calendar promises**, and mandatory checkpoints after
M0/M1/M2/M3. The 4–5-engineer estimate is retained as **Profile B (secondary)**.

### DEFECT-6 — issues not machine-readable — RESOLVED
Created **`docs/program/mvp-issues.yaml`** — the canonical manifest. Every issue
carries: `id, title, body, epic, milestone, priority, size, risk, critical_path,
labels, spec_anchors, dependencies, acceptance_criteria, testing_requirements,
documentation_requirements, definition_of_done`. The Markdown breakdown is now
**generated** from it (validator `gen-md`) and byte-checked for sync (gate V11), so
the two can never disagree.

---

## 2. Full-program audit (all 92 issues)

Performed by `tools/program-validator.py` (delivery tooling, not product code):

| Check | Gate | Result |
|---|---|---|
| Required fields present on every issue | V1 | PASS |
| Duplicate issue IDs | V2 | **0** |
| ID format + epic-prefix match | V2 | PASS |
| Every dependency points to a real issue; no self-deps | V3 | **0 missing** |
| Dependency cycles (Kahn) | V4 | **0** |
| No dependency on a later milestone (else justified exception) | V5 | **0 violations**, 0 exceptions needed |
| Gate issues exist and sit in their milestone (⇒ every exit reachable) | V6 | PASS |
| Size ∈ {XS,S,M,L}; **XL banned**; risk/priority/milestone valid | V7 | PASS |
| ≥1 testable AC, ≥1 spec anchor, non-empty body, mvp+epic labels | V8 | PASS |
| Every spec-anchor file path exists in the repo | V9 | PASS |
| Critical-path flags == computed set | V10 | PASS |
| Markdown breakdown byte-identical to generated | V11 | PASS |

```
$ python3 tools/program-validator.py validate
issues: 92  per-milestone: M0=20 M1=31 M2=16 M3=25
critical-path (computed): 45
RESULT: PASS (V1–V11 all green)
```

Additional audited properties (from the prompt's checklist):
- **No issue silently introduces architecture** — every issue's `spec_anchors`
  resolve to an existing frozen doc/ADR (V9); reviewer confirmed each AC restates
  spec behaviour, not new design. The two "scaffolding" issues (EP-10.2 Assistant
  agent, EP-12.4 minimal ledger) are explicitly required by frozen gates/conformance,
  not new decisions.
- **No XL / over-broad issues** — V7 bans XL; the seven `L` items (EP-02.5, EP-02.6,
  EP-07.4, EP-08.3, EP-09.2, EP-10.5, EP-11.5) each carry a session-plan requirement
  under Profile A §9.
- **Cross-cutting in the DoD** — observability, evals, cost, and the four invariants
  are DoD items 3–5, not optional issues.
- **Security invariants mandatory** — 9 issues carry the `invariant` label with a
  required security-review DoD item (EP-04.3/4/6, EP-05.3/6, EP-10.5, EP-14.2,
  EP-15.5).

---

## 3. Issue IDs added / split / renamed

| Change | From | To | Cause |
|---|---|---|---|
| Split | EP-05.4 (capability tokens, cyclic) | EP-05.4 (library) + **EP-05.6** (enforcement) | DEFECT-1 |
| Added | — | **EP-10.2** (Assistant agent v0) | DEFECT-2 (real M1 agent) |
| Split | EP-10.1 (runtime, M2, incl. tools) | EP-10.1 (minimal runtime, M1) + **EP-10.3** (tool loop, M3) | DEFECT-2 |
| Renumbered | old EP-10.2/3/4/5 | EP-10.4 Research, EP-10.5 Coding, EP-10.6 conformance, EP-10.7 worker pool | consequence of the split |

Net issue count: **89 → 92** (+3). Counts are computed by the validator, never
hand-tallied.

---

## 4. Validation gates (sprint completion criteria)

| Gate | Required | Actual |
|---|---|---|
| Missing dependency count | 0 | **0** |
| Duplicate issue ID count | 0 | **0** |
| Dependency cycle count | 0 | **0** |
| Invalid milestone-dependency count | 0 or justified | **0** |
| M1 includes a real Agent end-to-end path | yes | **yes** (EP-10.1+10.2 in M1, gate issue) |
| Every milestone has a reachable exit path | yes | **yes** (V6) |
| Every issue in the machine-readable manifest | yes | **yes** (92/92) |
| Markdown ⇄ manifest counts match | yes | **yes** (V11 byte-identical) |
| Critical-path count recalculated | yes | **45** (computed) |
| Architecture docs & ADRs unchanged | yes | **yes** (`git status docs/architecture docs/adr` empty) |
| Git diff contains no application production code | yes | **yes** (only docs/ + tools/ + README) |
| No GitHub issues created yet | yes | **yes** |

---

## 5. Remaining delivery risks

Carried into [engineering-program.md §12](engineering-program.md#12-program-level-delivery-risks-not-architecture):
critical-path novel components (assemblers/blackboard/router/runtime) are the main
schedule risk (spike-first mitigates); Solo+AI context loss between sessions
(mitigated by self-contained issues + manifest-as-truth); freeze erosion under
pressure (mitigated by `frozen-element` gate + escalation rule 2 + zero
frozen-editing issues). None are architectural.

---

## 6. Final status

**M0 is fully validated and ready for GitHub issue creation** (20 issues, all
gates green, all dependencies internal to M0 or none). M1–M3 remain validated in
the manifest and are created progressively after each milestone checkpoint (§11).

### READY FOR M0 ISSUE CREATION
