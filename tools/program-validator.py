#!/usr/bin/env python3
"""PabloAI delivery-program validator & generator.

Repository DELIVERY TOOLING — not PabloAI production code.

Canonical source of truth: docs/program/mvp-issues.yaml
Generated artifact:        docs/program/mvp-issue-breakdown.md

Subcommands:
  validate            run every check; exit 1 on any failure
  cp [--write]        recompute critical-path flags from the graph;
                      --write rewrites critical_path: lines in the YAML in place
  gen-md [--check]    regenerate the Markdown breakdown from the manifest;
                      --check diffs against the existing file instead of writing

Checks performed by `validate`:
  V1  YAML parses; required fields present on every issue
  V2  duplicate issue IDs = 0; ID format EP-NN.K; epic prefix matches
  V3  every dependency points to a real issue; no self-dependency
  V4  dependency cycles = 0 (Kahn topological sort)
  V5  no issue depends on an issue in a LATER milestone
      (exceptions must be listed in `milestone_dep_exceptions`)
  V6  every gate issue exists and sits in its declared milestone
      (=> every milestone exit is reachable: deps are valid + acyclic + ordered)
  V7  sizes limited to XS/S/M/L (XL is banned), risk/priority/milestone valid
  V8  every issue has >=1 acceptance criterion, >=1 spec anchor, non-empty body,
      labels include "mvp" and its epic label
  V9  every spec anchor's file path exists in the repository
  V10 critical_path flags exactly match the recomputed set (see `cp`)
  V11 the Markdown breakdown is byte-identical to what gen-md produces
      (=> Markdown and manifest counts can never disagree)
"""

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "docs" / "program" / "mvp-issues.yaml"
BREAKDOWN = ROOT / "docs" / "program" / "mvp-issue-breakdown.md"

SIZES = {"XS": 0.5, "S": 1.0, "M": 2.5, "L": 5.0}
RISKS = {"low", "medium", "high"}
PRIORITIES = {"P0", "P1", "P2"}
ID_RE = re.compile(r"^EP-\d{2}\.\d+$")

REQUIRED_FIELDS = [
    "id", "title", "body", "epic", "milestone", "priority", "size", "risk",
    "critical_path", "labels", "spec_anchors", "dependencies",
    "acceptance_criteria", "testing_requirements",
    "documentation_requirements", "definition_of_done",
]


def load():
    data = yaml.safe_load(MANIFEST.read_text())
    return data


def index(data):
    return {i["id"]: i for i in data["issues"]}


def topo_sort(issues, by_id):
    """Kahn's algorithm. Returns (order, cyclic_ids)."""
    indeg = {i["id"]: 0 for i in issues}
    dependents = {i["id"]: [] for i in issues}
    for i in issues:
        for d in i.get("dependencies", []):
            if d in indeg:
                indeg[i["id"]] += 1
                dependents[d].append(i["id"])
    queue = sorted([n for n, deg in indeg.items() if deg == 0])
    order = []
    while queue:
        n = queue.pop(0)
        order.append(n)
        for m in dependents[n]:
            indeg[m] -= 1
            if indeg[m] == 0:
                queue.append(m)
        queue.sort()
    cyclic = [n for n, deg in indeg.items() if deg > 0]
    return order, cyclic


def compute_cp(data, by_id, order):
    """Critical path = union, over every milestone gate issue, of all nodes on
    a maximum-weight dependency chain ending at that gate issue.
    Weight of an issue = its size in days (SIZES)."""
    dist = {}
    for iid in order:
        issue = by_id[iid]
        w = SIZES[issue["size"]]
        deps = [d for d in issue.get("dependencies", []) if d in by_id]
        dist[iid] = w + (max((dist[d] for d in deps), default=0.0))

    cp = set()

    def mark(iid):
        if iid in cp:
            return
        cp.add(iid)
        issue = by_id[iid]
        w = SIZES[issue["size"]]
        target = dist[iid] - w
        for d in issue.get("dependencies", []):
            if d in dist and abs(dist[d] - target) < 1e-9:
                mark(d)

    for _, gates in data.get("gate_issues", {}).items():
        for g in gates:
            if g in by_id:
                mark(g)
    return cp, dist


def gen_markdown(data, by_id, cp_count):
    issues = data["issues"]
    epics = data["epics"]
    milestones = data["milestone_order"]
    n = len(issues)

    def epic_issues(ep):
        return [i for i in issues if i["epic"] == ep]

    lines = []
    a = lines.append
    a("# PabloAI — MVP Issue Breakdown (M0–M3)")
    a("")
    a("> **GENERATED FILE — do not edit by hand.**")
    a("> Canonical source of truth: [`mvp-issues.yaml`](mvp-issues.yaml).")
    a("> Regenerate with `python3 tools/program-validator.py gen-md`;")
    a("> validate with `python3 tools/program-validator.py validate`.")
    a("")
    a(f"Companion to the [Engineering Program](engineering-program.md). **{n} issues across")
    a(f"{len(epics)} epics** for milestones M0–M3. Format per issue:")
    a("")
    a("> **EP-NN.K — Title** `[Size] [Milestone] [CP?]`")
    a("> Spec: anchor · Deps: blockers")
    a("> **AC:** testable acceptance criteria")
    a("")
    a("Sizes: XS ≤½d · S 1d · M 2–3d · L 1wk (L requires a session plan under the")
    a("Solo + AI profile; XL is banned by the validator). `CP` = computed critical")
    a("path. Every issue inherits the global")
    a("[DoR/DoD](engineering-program.md#7-definition-of-ready-dor).")
    a("")

    for ep in sorted(epics):
        eis = epic_issues(ep)
        if not eis:
            continue
        ms = sorted({i["milestone"] for i in eis}, key=milestones.index)
        span = ms[0] if len(ms) == 1 else f"{ms[0]}–{ms[-1]}"
        a("---")
        a("")
        a(f"## {ep} — {epics[ep]} ({span})")
        a("")
        for i in eis:
            flags = f"`[{i['size']}] [{i['milestone']}]" + (" [CP]`" if i["critical_path"] else "`")
            a(f"**{i['id']} — {i['title']}** {flags}")
            anchors = " · ".join(i["spec_anchors"])
            deps = ", ".join(i["dependencies"]) if i["dependencies"] else "none"
            a(f"Spec: {anchors}")
            a(f"Deps: {deps}")
            a("**AC:**")
            for ac in i["acceptance_criteria"]:
                a(f"- {ac}")
            a("")

    a("---")
    a("")
    a("## Issue count summary (computed)")
    a("")
    header = "| Epic | " + " | ".join(milestones) + " | Total |"
    a(header)
    a("|" + "---|" * (len(milestones) + 2))
    totals = {m: 0 for m in milestones}
    for ep in sorted(epics):
        eis = epic_issues(ep)
        if not eis:
            continue
        row = [f"{ep} {epics[ep]}"]
        for m in milestones:
            c = sum(1 for i in eis if i["milestone"] == m)
            totals[m] += c
            row.append(str(c) if c else "–")
        row.append(str(len(eis)))
        a("| " + " | ".join(row) + " |")
    a("| **Total** | " + " | ".join(f"**{totals[m]}**" for m in milestones)
      + f" | **{n}** |")
    a("")
    a(f"Critical-path issues: **{cp_count} of {n}** — computed from the corrected")
    a("dependency graph by `tools/program-validator.py cp` (union of maximum-weight")
    a("chains ending at each milestone's gate issues). Counts in this file are")
    a("generated, never hand-edited.")
    a("")
    return "\n".join(lines)


def validate():
    errors = []
    warn = []

    # V1 parse + fields
    try:
        data = load()
    except Exception as e:  # noqa: BLE001
        print(f"FAIL V1: manifest does not parse: {e}")
        return 1
    issues = data.get("issues", [])
    for i in issues:
        for f in REQUIRED_FIELDS:
            if f not in i:
                errors.append(f"V1: {i.get('id','<no id>')} missing field '{f}'")

    # V2 ids
    seen = set()
    for i in issues:
        iid = i["id"]
        if iid in seen:
            errors.append(f"V2: duplicate id {iid}")
        seen.add(iid)
        if not ID_RE.match(iid):
            errors.append(f"V2: bad id format {iid}")
        if not iid.startswith(i["epic"] + "."):
            errors.append(f"V2: id {iid} does not match epic {i['epic']}")
        if i["epic"] not in data["epics"]:
            errors.append(f"V2: {iid} unknown epic {i['epic']}")
    by_id = index(data)

    # V3 deps
    for i in issues:
        for d in i["dependencies"]:
            if d not in by_id:
                errors.append(f"V3: {i['id']} depends on missing issue {d}")
            if d == i["id"]:
                errors.append(f"V3: {i['id']} depends on itself")

    # V4 cycles
    order, cyclic = topo_sort(issues, by_id)
    if cyclic:
        errors.append(f"V4: dependency cycle involving: {sorted(cyclic)}")

    # V5 milestone ordering
    morder = data["milestone_order"]
    exceptions = set(data.get("milestone_dep_exceptions", []))
    for i in issues:
        for d in i["dependencies"]:
            if d in by_id:
                if morder.index(by_id[d]["milestone"]) > morder.index(i["milestone"]):
                    key = f"{i['id']} <- {d}"
                    if key not in exceptions:
                        errors.append(
                            f"V5: {i['id']} ({i['milestone']}) depends on later-milestone "
                            f"{d} ({by_id[d]['milestone']})")

    # V6 gates
    for m, gates in data.get("gate_issues", {}).items():
        for g in gates:
            if g not in by_id:
                errors.append(f"V6: gate issue {g} for {m} does not exist")
            elif by_id[g]["milestone"] != m:
                errors.append(f"V6: gate issue {g} is in {by_id[g]['milestone']}, not {m}")

    # V7 enums
    for i in issues:
        if i["size"] not in SIZES:
            errors.append(f"V7: {i['id']} invalid/banned size '{i['size']}'")
        if i["risk"] not in RISKS:
            errors.append(f"V7: {i['id']} invalid risk '{i['risk']}'")
        if i["priority"] not in PRIORITIES:
            errors.append(f"V7: {i['id']} invalid priority '{i['priority']}'")
        if i["milestone"] not in morder:
            errors.append(f"V7: {i['id']} invalid milestone '{i['milestone']}'")

    # V8 content
    for i in issues:
        if not i["acceptance_criteria"]:
            errors.append(f"V8: {i['id']} has no acceptance criteria")
        if not i["spec_anchors"]:
            errors.append(f"V8: {i['id']} has no spec anchors")
        if not str(i["body"]).strip():
            errors.append(f"V8: {i['id']} has empty body")
        if "mvp" not in i["labels"]:
            errors.append(f"V8: {i['id']} missing 'mvp' label")
        if f"epic:{i['epic']}" not in i["labels"]:
            errors.append(f"V8: {i['id']} missing epic label")

    # V9 spec anchors resolve
    for i in issues:
        for anchor in i["spec_anchors"]:
            path = anchor.split("#")[0]
            if not (ROOT / path).exists():
                errors.append(f"V9: {i['id']} spec anchor path missing: {path}")

    # V10 critical path flags match computed
    if not cyclic:
        cp, _ = compute_cp(data, by_id, order)
        flagged = {i["id"] for i in issues if i["critical_path"]}
        extra = sorted(flagged - cp)
        missing = sorted(cp - flagged)
        if extra:
            errors.append(f"V10: flagged CP but not computed: {extra}")
        if missing:
            errors.append(f"V10: computed CP but not flagged: {missing}")
        cp_count = len(cp)
    else:
        cp_count = -1

    # V11 markdown sync
    if not errors:
        expected = gen_markdown(data, by_id, cp_count)
        actual = BREAKDOWN.read_text() if BREAKDOWN.exists() else ""
        if expected != actual:
            errors.append("V11: mvp-issue-breakdown.md is out of sync with the manifest "
                          "(run: python3 tools/program-validator.py gen-md)")

    # report
    counts = {}
    for i in issues:
        counts[i["milestone"]] = counts.get(i["milestone"], 0) + 1
    print(f"issues: {len(issues)}  per-milestone: "
          + " ".join(f"{m}={counts.get(m,0)}" for m in morder))
    if not cyclic:
        print(f"critical-path (computed): {cp_count}")
    for w in warn:
        print(f"WARN: {w}")
    if errors:
        for e in errors:
            print(f"FAIL {e}")
        print(f"\nRESULT: FAIL ({len(errors)} error(s))")
        return 1
    print("\nRESULT: PASS (V1–V11 all green)")
    return 0


def cp_cmd(write):
    data = load()
    by_id = index(data)
    order, cyclic = topo_sort(data["issues"], by_id)
    if cyclic:
        print(f"cannot compute CP: cycle involving {sorted(cyclic)}")
        return 1
    cp, dist = compute_cp(data, by_id, order)
    print(f"computed critical-path set ({len(cp)}):")
    for iid in sorted(cp):
        print(f"  {iid}  (chain-weight {dist[iid]:.1f}d)")
    if write:
        text = MANIFEST.read_text()
        out = []
        current = None
        for line in text.splitlines():
            m = re.match(r"^  - id: (EP-\d{2}\.\d+)\s*$", line)
            if m:
                current = m.group(1)
            m2 = re.match(r"^(\s*)critical_path:\s*(true|false)\s*$", line)
            if m2 and current:
                line = f"{m2.group(1)}critical_path: {'true' if current in cp else 'false'}"
            out.append(line)
        MANIFEST.write_text("\n".join(out) + "\n")
        print(f"wrote critical_path flags for {len(data['issues'])} issues")
    return 0


def gen_md_cmd(check):
    data = load()
    by_id = index(data)
    order, cyclic = topo_sort(data["issues"], by_id)
    if cyclic:
        print(f"cannot generate: cycle involving {sorted(cyclic)}")
        return 1
    cp, _ = compute_cp(data, by_id, order)
    content = gen_markdown(data, by_id, len(cp))
    if check:
        actual = BREAKDOWN.read_text() if BREAKDOWN.exists() else ""
        if content == actual:
            print("gen-md --check: in sync")
            return 0
        print("gen-md --check: OUT OF SYNC")
        return 1
    BREAKDOWN.write_text(content)
    print(f"wrote {BREAKDOWN} ({len(content.splitlines())} lines)")
    return 0


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    cmd = args[0]
    if cmd == "validate":
        return validate()
    if cmd == "cp":
        return cp_cmd("--write" in args)
    if cmd == "gen-md":
        return gen_md_cmd("--check" in args)
    print(f"unknown command: {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
