# PabloAI — Delivery Program Validation Report (v1.1.1)

Records the machine-validation state of the MVP delivery program after two
sprints: the **v1.1 Correction Sprint** (six confirmed defects) and the **v1.1.1
Integrity Sprint** (validator hardening + recomputation). Architecture and ADRs
were **not** modified.

Reproduce every result from a clean environment (see
[`tools/README.md`](../../tools/README.md)):

```
pip install -r tools/requirements.txt
python3 tools/program-validator.py validate      # V1–V16, exit 0 on pass
python3 tools/program-validator.py cp            # the computed critical path
python3 tools/program-validator.py gen-md --check # Markdown ⇄ manifest sync
python3 tools/program-validator.py stats         # computed counts (no hand-tallying)
python3 tools/test_program_validator.py          # 12 validator self-tests
```

---

## 1. Provenance of every number in this report

All counts below are **computed** by `program-validator.py stats` / `validate`, not
hand-maintained (this itself was DEFECT-2 of the Integrity Sprint):

```
$ python3 tools/program-validator.py stats
issues:          92
per_milestone:   M0=20 M1=31 M2=16 M3=25
per_size:        L=7 M=61 S=24
invariant:       8
critical_path:   21
```

---

## 2. Integrity Sprint (v1.1.1) — corrections

| # | Correction | Evidence |
|---|---|---|
| **I-1 Spec-anchor fragments** | Validator V11 now generates **GitHub-compatible heading slugs** (lowercase, punctuation-strip, spaces→hyphens, duplicate `-1/-2` suffixing) and checks each anchor's `#fragment` against the target file's real headings. Fixed 6 broken anchors (EP-02.4/10.1/10.2/10.3 → `#128-contract-3--agent---memorystore-eventbus`; EP-15.3/15.4 → `#236-acceptance-thresholds-concrete-defaults`). | `test_github_slug_known_headings`, V11 |
| **I-2 Report count from data** | Invariant count is now **computed** (`stats` → 8), not prose. The old report said "9"; the manifest has **8** (`EP-04.3, 04.4, 04.6, 05.3, 05.6, 10.5, 14.2, 15.5`). | `stats` |
| **I-3 Milestone-exit model** | New **V8**: one synthetic exit node per milestone depends on its terminal issues; every issue must be **reachable from a milestone entry** and **reach a milestone exit** (be in an exit's transitive dependency closure) or be listed in `non_gating_issues` with a reason. CP is now computed against these exits (§4). | V8, `test_issue_not_connected_to_exit` |
| **I-4 Size-weight SSOT** | `size_weights_days` in the manifest is canonical; **V14** fails if the validator's internal default disagrees — no silent drift. | V14, `test_size_weight_drift` |
| **I-5 Stronger schema** | V1/V2 now check top-level + issue field **types**, non-empty `testing_requirements`/`documentation_requirements`/`definition_of_done`, duplicate dependency ids, duplicate labels. V7 checks gate/exit milestone keys ∈ `milestone_order` and gate-issue duplication. V15 flags accidental empty MVP epics (vs declared `future_epics`). | V1,V2,V7,V15 |
| **I-6 Freeze-claim accuracy** | Report now separates machine-validated / manually-reviewed / git-diff evidence (§6) and no longer calls "zero frozen-editing issues" *validator-enforceable*. | §6 |
| **I-7 Reproducible tooling** | Added `tools/requirements.txt` (PyYAML only; no app runtime deps) and `tools/README.md` (clean-env commands). | files |
| **I-8 Validator tests** | Added `tools/test_program_validator.py`: 12 tests incl. the 8 required negative fixtures (missing dep, cycle, missing file, invalid fragment, issue-not-connected-to-exit, duplicate deps, size-weight drift, Markdown drift). | 12/12 pass |

---

## 3. Correction Sprint (v1.1) — the six confirmed defects (recap)

- **DEFECT-1** circular dep EP-05.4⇄EP-12.1 → split into **EP-05.4** (capability-token
  library) + **EP-05.6** (end-to-end enforcement). Acyclic (V5).
- **DEFECT-2** M1 exit mismatch → **EP-10.1** minimal runtime + **EP-10.2** Assistant
  agent v0 in **M1** (an M1 gate); tool loop/Research/Coding remain M3.
- **DEFECT-3** order claim → documented delivery-level refinement of Roadmap §37
  (honors rule 5), no longer "verbatim".
- **DEFECT-4** M0 bootstrap AC → split infra health / Ollama smoke / app health
  endpoint (EP-06.2) / provider conformance (EP-07.3); each AC achievable from its
  own deps.
- **DEFECT-5** delivery profile → primary **Solo + AI** profile (WIP=1, roles,
  escalation, session sizing, no calendar promises, M0–M3 checkpoints).
- **DEFECT-6** machine-readability → canonical `mvp-issues.yaml`; Markdown generated
  and byte-checked (V13).

---

## 4. Critical-path definition & computed count (recomputed)

**Definition (exact):** build one synthetic exit node per milestone depending on
that milestone's *terminal* issues (in-milestone sinks, minus `non_gating`, or an
explicit `milestone_exit_dependencies` override); weight each issue by
`size_weights_days[size]`; the **critical path is the union, over every
milestone-exit node, of all issues on a maximum-weight dependency path terminating
at that node**.

**Computed count: 21 of 92** (was 45 under the previous gate-issue anchoring — the
value was recomputed, not preserved). Longest pole ≈ 34.5 ideal-days ends at the
M3 exit through the planning-engine tail. `validate` V12 fails if the manifest's
`critical_path` flags drift from this computation.

---

## 5. Full validation gate results (V1–V16)

```
$ python3 tools/program-validator.py validate
issues: 92  per-milestone: M0=20 M1=31 M2=16 M3=25
critical-path (computed): 21
RESULT: PASS (V1–V16 all green)
```

| Gate | Checks | Result |
|---|---|---|
| V1 | top-level + issue fields present with correct container types | PASS |
| V2 | issue field types; non-empty testing/docs/DoD; no dup deps/labels | PASS |
| V3 | unique IDs; ID format; epic-prefix; known epic | PASS (0 dups) |
| V4 | deps reference real issues; no self-dep | PASS (0 missing) |
| V5 | dependency cycles (Kahn) | **0** |
| V6 | no later-milestone dependency (else justified) | **0** (0 exceptions) |
| V7 | gate/exit keys ∈ milestone_order; no dup gate/exit ids; membership | PASS |
| V8 | milestone-exit reachability + coverage; non_gating discipline | PASS |
| V9 | size ∈ {XS,S,M,L} (XL banned); risk/priority/milestone valid | PASS |
| V10 | ≥1 AC, ≥1 spec anchor, non-empty body, mvp+epic labels | PASS |
| V11 | spec-anchor **file _and_ `#fragment` (slug)** resolve | PASS |
| V12 | critical_path flags == computed set | PASS |
| V13 | Markdown breakdown byte-identical to generated | PASS |
| V14 | size-weight single source of truth (no code/manifest drift) | PASS |
| V15 | no accidental empty MVP epic (vs declared future_epics) | PASS |
| V16 | non_gating reasons non-empty and reference real issues | PASS |

Validator self-tests: **12/12 pass** (`python3 tools/test_program_validator.py`).

---

## 6. Property provenance — what is proven vs reviewed vs evidenced (DEFECT I-6)

Honest separation of how each claimed property is established:

### Machine-validated (by `program-validator.py`, reproducible)
Graph acyclicity; no missing/duplicate/later-milestone deps; milestone-exit
reachability & coverage; every issue has testable AC + a spec anchor whose file and
heading-fragment resolve; XL banned; size-weight SSOT; computed CP flags; Markdown⇄
manifest byte-sync; no accidental empty epics. **These cannot silently regress** —
CI runs `validate` + `gen-md --check` + the self-tests.

### Manually reviewed (human/TPM judgement, NOT machine-proven)
- That each issue's acceptance criteria **restate frozen-spec behaviour rather than
  introduce new architecture**. The validator proves the anchor *resolves*; it does
  **not** prove the issue faithfully implements only that spec. This is a reviewer
  assertion.
- That the two scaffolding issues (EP-10.2 Assistant agent, EP-12.4 minimal effect
  ledger) are demanded by frozen gates/conformance, not new decisions.
- That no issue's *intent* edits a frozen element. There is **no machine rule** that
  proves an arbitrary issue won't touch `docs/architecture` or `docs/adr` — the
  guardrails are process (the `frozen-element` label + §27.6 change-approval + the
  DoD), not a validator check. The earlier phrase calling this
  "validator-enforceable" was inaccurate and has been removed.

### Git-diff evidence (this sprint)
- `docs/architecture/` and `docs/adr/` are **untouched** — established by
  `git status`/`git diff`, not by the validator (see §7 of the final response).

---

## 7. Remaining delivery risks
Unchanged from v1.1 and non-architectural: novel critical-path components
(assemblers, blackboard, router, runtime) are the main schedule risk (spike-first);
Solo+AI cross-session context loss (self-contained issues + manifest-as-truth);
freeze erosion under pressure (process guardrails per §6, not a validator rule).

---

## 8. Final status

M0 is fully validated (20 issues, all internal deps, every gate green) and the whole
92-issue manifest passes V1–V16 with 12/12 validator self-tests. No GitHub issues,
milestones, labels, or Projects were created.

### READY FOR M0 ISSUE CREATION
