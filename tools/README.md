# tools

> **Two things share this directory, on purpose — read this first.**
>
> Per [§25.1 Repository layout](../docs/architecture/25-developer-experience.md#251-repository-layout),
> `/tools` is the architecturally-specified product module for **first-party
> `Tool` implementations + the MCP client** (the `Tool` contract,
> [§12.7](../docs/architecture/12-core-contracts.md#127-contract-2--tool)).
> Those land in a later epic (EP-12).
>
> Today, this directory also holds **repository delivery/development
> tooling** — the scripts documented below — which predates that
> architectural role and is explicitly **not PabloAI product code**. Both are
> real Python packages under `/tools`; this README documents the
> delivery/development half.

## Delivery-program tooling

Repository **delivery tooling** for the PabloAI engineering program — **not**
PabloAI application/production code, and it declares **no application runtime
dependencies**. It validates and generates the delivery artifacts under
[`docs/program/`](../docs/program/).

- `program-validator.py` — validates the issue manifest, computes the critical
  path, and generates the Markdown breakdown.
- `test_program_validator.py` — fixture-based self-tests proving the validator
  fails on each defect class.
- `requirements.txt` — the single dependency (PyYAML).

## Repository development tooling

- `check_module_boundaries.py` — AST-based, dependency-free lint enforcing the
  cross-module import rule from
  [§25.1](../docs/architecture/25-developer-experience.md#251-repository-layout)
  ("a lint rule forbids cross-module imports of internals — only
  contracts/public APIs"). Run: `python3 tools/check_module_boundaries.py`.
- `test_check_module_boundaries.py` — self-tests, including seeded-violation
  fixtures. Run: `python3 tools/test_check_module_boundaries.py`.

## Clean-environment setup & commands

Requires **Python ≥ 3.9**. From the repository root:

```bash
# 1. Isolated environment with only the tooling dependency
python3 -m venv .venv
. .venv/bin/activate
pip install -r tools/requirements.txt        # installs PyYAML only

# 2. Validate the manifest (all gates V1–V16; exit 1 on any failure)
python3 tools/program-validator.py validate

# 3. Compute / print the critical path
python3 tools/program-validator.py cp

# 4. Confirm the generated Markdown is in sync with the manifest
python3 tools/program-validator.py gen-md --check

# 5. (maintainers) recompute CP flags and regenerate the Markdown after edits
python3 tools/program-validator.py cp --write
python3 tools/program-validator.py gen-md

# 6. Print computed counts (for report prose — never hand-maintained)
python3 tools/program-validator.py stats

# 7. Run the validator self-tests
python3 tools/test_program_validator.py          # stdlib runner (exit 0 = pass)
#   or, if pytest is available:
pytest tools/test_program_validator.py
```

## Editing workflow (no drift)

The manifest [`docs/program/mvp-issues.yaml`](../docs/program/mvp-issues.yaml) is
the **only** place issues are edited. After any edit:

```
python3 tools/program-validator.py cp --write   # recompute critical_path flags
python3 tools/program-validator.py gen-md        # regenerate the breakdown
python3 tools/program-validator.py validate      # must print RESULT: PASS
```

CI should run steps `validate` and `gen-md --check` (and the self-tests); a drift
or graph defect fails the build.
