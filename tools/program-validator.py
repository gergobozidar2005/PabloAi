#!/usr/bin/env python3
"""PabloAI delivery-program validator & generator.

Repository DELIVERY TOOLING — not PabloAI production code.

Canonical source of truth: docs/program/mvp-issues.yaml
Generated artifact:        docs/program/mvp-issue-breakdown.md

Subcommands:
  validate            run every check (V1-V16); exit 1 on any failure
  cp [--write]        recompute critical-path flags from the milestone-exit graph;
                      --write rewrites critical_path: lines in the YAML in place
  gen-md [--check]    regenerate the Markdown breakdown from the manifest;
                      --check diffs against the existing file instead of writing
  stats               print computed counts (issues, per-milestone, invariant,
                      critical-path, per-size) — for report prose, so no count is
                      hand-maintained

Checks performed by `validate`:
  V1  top-level manifest fields present with correct types; issue fields present
  V2  issue field TYPES correct; non-empty testing/documentation/definition_of_done;
      no duplicate dependency ids within an issue; no duplicate labels
  V3  duplicate issue IDs = 0; ID format EP-NN.K; epic prefix matches; epic known
  V4  every dependency points to a real issue; no self-dependency
  V5  dependency cycles = 0 (Kahn topological sort)
  V6  no issue depends on an issue in a LATER milestone
      (exceptions must be listed in `milestone_dep_exceptions`)
  V7  gate/exit milestone keys match milestone_order exactly; no duplicate gate/exit
      issue ids; every gate/exit issue exists and sits in its declared milestone
  V8  MILESTONE-EXIT MODEL: synthetic exit node per milestone depends on the
      milestone's terminal issues (explicit milestone_exit_dependencies if given,
      else auto-derived in-milestone sinks, minus non_gating). Every issue must be
      reachable from a milestone entry AND reach a milestone exit (be in the
      transitive dependency closure of some exit), unless listed in non_gating_issues
      with a reason. non_gating issues must have nothing depending on them.
  V9  sizes limited to XS/S/M/L (XL banned), risk/priority/milestone valid
  V10 every issue has >=1 acceptance criterion, >=1 spec anchor, non-empty body,
      labels include "mvp" and its epic label
  V11 every spec anchor's FILE exists AND, when a #fragment is present, the fragment
      matches a GitHub-compatible heading slug in that file (with duplicate-heading
      -1/-2 suffixing)
  V12 critical_path flags exactly match the recomputed set (see `cp`)
  V13 the Markdown breakdown is byte-identical to what gen-md produces
  V14 size_weights_days: manifest values are canonical; fail if the code default
      disagrees (single source of truth, no silent drift)
  V15 every epic in `epics` has >=1 issue, OR is declared in `future_epics`
      (intentional placeholder); no accidental empty MVP epic
  V16 non_gating_issues reasons are non-empty strings and reference real issues
"""

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "docs" / "program" / "mvp-issues.yaml"
BREAKDOWN = ROOT / "docs" / "program" / "mvp-issue-breakdown.md"

# Code default is a CROSS-CHECK only; the manifest's size_weights_days is canonical (V14).
SIZES_DEFAULT = {"XS": 0.5, "S": 1.0, "M": 2.5, "L": 5.0}
RISKS = {"low", "medium", "high"}
PRIORITIES = {"P0", "P1", "P2"}
ID_RE = re.compile(r"^EP-\d{2}\.\d+$")

REQUIRED_ISSUE_FIELDS = {
    "id": str, "title": str, "body": str, "epic": str, "milestone": str,
    "priority": str, "size": str, "risk": str, "critical_path": bool,
    "labels": list, "spec_anchors": list, "dependencies": list,
    "acceptance_criteria": list, "testing_requirements": list,
    "documentation_requirements": list, "definition_of_done": list,
}
REQUIRED_TOP_FIELDS = {
    "version": int, "milestone_order": list, "epics": dict,
    "gate_issues": dict, "issues": list, "size_weights_days": dict,
}
NONEMPTY_LIST_FIELDS = [
    "acceptance_criteria", "spec_anchors", "testing_requirements",
    "documentation_requirements", "definition_of_done", "labels",
]


# ─────────────────────────── GitHub heading slugs ───────────────────────────
def github_slug(text: str) -> str:
    """Replicate github-slugger: lowercase, strip HTML, remove punctuation that is
    not word/space/hyphen, spaces->hyphens (runs NOT collapsed)."""
    s = text.strip().lower()
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"[^\w\s-]", "", s, flags=re.UNICODE)
    s = re.sub(r"\s", "-", s)
    return s


def heading_slugs(md_path: Path) -> set:
    """Return the set of GitHub anchor slugs for all ATX headings in a Markdown
    file, applying duplicate-heading -1/-2 suffixing, skipping fenced code."""
    slugs = set()
    counts = {}
    in_fence = False
    for line in md_path.read_text().splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if not m:
            continue
        base = github_slug(m.group(2))
        n = counts.get(base, 0)
        slug = base if n == 0 else f"{base}-{n}"
        counts[base] = n + 1
        slugs.add(slug)
    return slugs


# ─────────────────────────── graph helpers ───────────────────────────
def load():
    return yaml.safe_load(MANIFEST.read_text())


def index(data):
    return {i["id"]: i for i in data["issues"]}


def topo_sort(issues, by_id):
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


def exit_deps(data, by_id):
    """Return {milestone: [issue ids the synthetic exit node depends on]}.
    Explicit milestone_exit_dependencies wins; else auto-derive in-milestone sinks.
    non_gating issues are excluded."""
    non_gating = set(data.get("non_gating_issues", {}))
    explicit = data.get("milestone_exit_dependencies")
    result = {}
    for m in data["milestone_order"]:
        if explicit and m in explicit:
            result[m] = [i for i in explicit[m] if i not in non_gating]
        else:
            in_m = [i["id"] for i in data["issues"] if i["milestone"] == m]
            depended_in_m = set()
            for i in data["issues"]:
                if i["milestone"] == m:
                    for d in i["dependencies"]:
                        if d in by_id and by_id[d]["milestone"] == m:
                            depended_in_m.add(d)
            result[m] = [i for i in in_m if i not in depended_in_m and i not in non_gating]
    return result


def transitive_closure(seed_ids, by_id):
    """All issues reachable by walking dependencies backward from seed_ids (inclusive)."""
    seen = set()
    stack = list(seed_ids)
    while stack:
        n = stack.pop()
        if n in seen or n not in by_id:
            continue
        seen.add(n)
        stack.extend(by_id[n]["dependencies"])
    return seen


def compute_cp(data, by_id, order):
    """CRITICAL PATH (exact definition):
      Build one synthetic exit node per milestone depending on that milestone's
      terminal issues (exit_deps). Each issue's weight = size_weights_days[size].
      The critical path is the union, over every milestone-exit node E, of all
      issues lying on a maximum-weight dependency path terminating at E (exit
      nodes contribute 0 weight). We mark an issue iff it lies on some maximum-
      weight path into some exit node."""
    weights = data["size_weights_days"]
    dist = {}
    for iid in order:
        w = weights[by_id[iid]["size"]]
        deps = [d for d in by_id[iid]["dependencies"] if d in by_id]
        dist[iid] = w + max((dist[d] for d in deps), default=0.0)

    cp = set()

    def mark(iid):
        if iid in cp:
            return
        cp.add(iid)
        w = weights[by_id[iid]["size"]]
        target = dist[iid] - w
        for d in by_id[iid]["dependencies"]:
            if d in dist and abs(dist[d] - target) < 1e-9:
                mark(d)

    for _m, deps in exit_deps(data, by_id).items():
        if not deps:
            continue
        best = max(dist[d] for d in deps)
        for d in deps:
            if abs(dist[d] - best) < 1e-9:
                mark(d)
    return cp, dist


# ─────────────────────────── stats ───────────────────────────
def compute_stats(data, by_id):
    order, cyclic = topo_sort(data["issues"], by_id)
    cp = compute_cp(data, by_id, order)[0] if not cyclic else set()
    per_ms = {m: 0 for m in data["milestone_order"]}
    per_size = {}
    inv = 0
    for i in data["issues"]:
        per_ms[i["milestone"]] += 1
        per_size[i["size"]] = per_size.get(i["size"], 0) + 1
        if "invariant" in i["labels"]:
            inv += 1
    return {
        "issues": len(data["issues"]),
        "per_milestone": per_ms,
        "per_size": per_size,
        "invariant": inv,
        "critical_path": len(cp),
        "cp_set": cp,
    }


# ─────────────────────────── markdown generation ───────────────────────────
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
    a("path (union of maximum-weight chains into each milestone-exit node). Every")
    a("issue inherits the global")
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
    a("| Epic | " + " | ".join(milestones) + " | Total |")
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
    a(f"Critical-path issues: **{cp_count} of {n}** — computed by")
    a("`tools/program-validator.py cp` as the union of maximum-weight dependency")
    a("chains terminating at each milestone-exit node. Counts here are generated,")
    a("never hand-edited.")
    a("")
    return "\n".join(lines)


# ─────────────────────────── validate ───────────────────────────
def validate(verbose=True):
    errors = []
    try:
        data = load()
    except Exception as e:  # noqa: BLE001
        print(f"FAIL V1: manifest does not parse: {e}")
        return 1

    # V1 top-level fields + types
    for f, t in REQUIRED_TOP_FIELDS.items():
        if f not in data:
            errors.append(f"V1: manifest missing top-level '{f}'")
        elif not isinstance(data[f], t):
            errors.append(f"V1: top-level '{f}' should be {t.__name__}")
    if errors:
        for e in errors:
            print(f"FAIL {e}")
        print(f"\nRESULT: FAIL ({len(errors)} error(s))")
        return 1

    issues = data["issues"]
    morder = data["milestone_order"]

    # V1/V2 issue fields present + typed + non-empty lists + dup deps/labels
    for i in issues:
        iid = i.get("id", "<no id>")
        for f, t in REQUIRED_ISSUE_FIELDS.items():
            if f not in i:
                errors.append(f"V1: {iid} missing field '{f}'")
            elif not isinstance(i[f], t):
                errors.append(f"V2: {iid} field '{f}' should be {t.__name__}")
        for f in NONEMPTY_LIST_FIELDS:
            if isinstance(i.get(f), list) and len(i[f]) == 0:
                errors.append(f"V2: {iid} '{f}' must be non-empty")
        if isinstance(i.get("body"), str) and not i["body"].strip():
            errors.append(f"V2: {iid} body is empty")
        deps = i.get("dependencies", [])
        if isinstance(deps, list) and len(deps) != len(set(deps)):
            errors.append(f"V2: {iid} has duplicate dependency ids")
        labs = i.get("labels", [])
        if isinstance(labs, list) and len(labs) != len(set(labs)):
            errors.append(f"V2: {iid} has duplicate labels")

    by_id = index(data)

    # V3 ids
    seen = set()
    for i in issues:
        iid = i["id"]
        if iid in seen:
            errors.append(f"V3: duplicate id {iid}")
        seen.add(iid)
        if not ID_RE.match(iid):
            errors.append(f"V3: bad id format {iid}")
        if not iid.startswith(i["epic"] + "."):
            errors.append(f"V3: id {iid} does not match epic {i['epic']}")
        if i["epic"] not in data["epics"]:
            errors.append(f"V3: {iid} unknown epic {i['epic']}")

    # V4 deps
    for i in issues:
        for d in i["dependencies"]:
            if d not in by_id:
                errors.append(f"V4: {i['id']} depends on missing issue {d}")
            if d == i["id"]:
                errors.append(f"V4: {i['id']} depends on itself")

    # V5 cycles
    order, cyclic = topo_sort(issues, by_id)
    if cyclic:
        errors.append(f"V5: dependency cycle involving: {sorted(cyclic)}")

    # V6 milestone ordering
    exceptions = set(data.get("milestone_dep_exceptions", []))
    for i in issues:
        for d in i["dependencies"]:
            if d in by_id and morder.index(by_id[d]["milestone"]) > morder.index(i["milestone"]):
                if f"{i['id']} <- {d}" not in exceptions:
                    errors.append(
                        f"V6: {i['id']} ({i['milestone']}) depends on later-milestone "
                        f"{d} ({by_id[d]['milestone']})")

    # V7 gate/exit keys + existence
    for label, struct in [("gate_issues", data.get("gate_issues", {})),
                          ("milestone_exit_dependencies", data.get("milestone_exit_dependencies", {}) or {})]:
        for m, ids in struct.items():
            if m not in morder:
                errors.append(f"V7: {label} key '{m}' not in milestone_order")
            if len(ids) != len(set(ids)):
                errors.append(f"V7: {label}[{m}] has duplicate issue ids")
            for g in ids:
                if g not in by_id:
                    errors.append(f"V7: {label}[{m}] references missing issue {g}")
                elif by_id[g]["milestone"] != m:
                    errors.append(f"V7: {label}[{m}] issue {g} is in {by_id[g]['milestone']}")

    # V8 milestone-exit model: reachability + coverage
    non_gating = data.get("non_gating_issues", {}) or {}
    if not cyclic:
        edeps = exit_deps(data, by_id)
        all_exit_seeds = [g for ids in edeps.values() for g in ids]
        covered = transitive_closure(all_exit_seeds, by_id)
        for i in issues:
            if i["id"] in non_gating:
                continue
            if i["id"] not in covered:
                errors.append(f"V8: {i['id']} reaches no milestone exit (dead issue) "
                              f"— connect it or mark non_gating with a reason")
        # non_gating issues must have nothing depending on them
        depended = {d for i in issues for d in i["dependencies"]}
        for ng in non_gating:
            if ng not in by_id:
                errors.append(f"V8: non_gating id {ng} does not exist")
            elif ng in depended:
                errors.append(f"V8: non_gating {ng} is depended on by another issue "
                              f"— it is actually required")
        # reachable-from-entry: every issue reachable forward from a root
        roots = [i["id"] for i in issues if not i["dependencies"]]
        fwd = set()
        dependents = {i["id"]: [] for i in issues}
        for i in issues:
            for d in i["dependencies"]:
                if d in dependents:
                    dependents[d].append(i["id"])
        stack = list(roots)
        while stack:
            n = stack.pop()
            if n in fwd:
                continue
            fwd.add(n)
            stack.extend(dependents[n])
        for i in issues:
            if i["id"] not in fwd:
                errors.append(f"V8: {i['id']} is not reachable from any milestone entry (root)")

    # V9 enums
    weights = data["size_weights_days"]
    for i in issues:
        if i["size"] not in weights:
            errors.append(f"V9: {i['id']} size '{i['size']}' has no weight / is banned")
        if i["size"] == "XL":
            errors.append(f"V9: {i['id']} size XL is banned (must be split)")
        if i["risk"] not in RISKS:
            errors.append(f"V9: {i['id']} invalid risk '{i['risk']}'")
        if i["priority"] not in PRIORITIES:
            errors.append(f"V9: {i['id']} invalid priority '{i['priority']}'")
        if i["milestone"] not in morder:
            errors.append(f"V9: {i['id']} invalid milestone '{i['milestone']}'")

    # V10 content
    for i in issues:
        if "mvp" not in i["labels"]:
            errors.append(f"V10: {i['id']} missing 'mvp' label")
        if f"epic:{i['epic']}" not in i["labels"]:
            errors.append(f"V10: {i['id']} missing epic label")

    # V11 spec anchors: file exists + fragment slug resolves
    slug_cache = {}
    for i in issues:
        for anchor in i["spec_anchors"]:
            path, _, frag = anchor.partition("#")
            fp = ROOT / path
            if not fp.exists():
                errors.append(f"V11: {i['id']} spec anchor file missing: {path}")
                continue
            if frag:
                if path not in slug_cache:
                    slug_cache[path] = heading_slugs(fp)
                if frag not in slug_cache[path]:
                    errors.append(f"V11: {i['id']} fragment '#{frag}' not a heading in {path}")

    # V12 critical path flags match computed
    if not cyclic:
        cp, _ = compute_cp(data, by_id, order)
        flagged = {i["id"] for i in issues if i["critical_path"]}
        if flagged - cp:
            errors.append(f"V12: flagged CP but not computed: {sorted(flagged - cp)}")
        if cp - flagged:
            errors.append(f"V12: computed CP but not flagged: {sorted(cp - flagged)}")
        cp_count = len(cp)
    else:
        cp_count = -1

    # V13 markdown sync
    if not errors and not cyclic:
        expected = gen_markdown(data, by_id, cp_count)
        actual = BREAKDOWN.read_text() if BREAKDOWN.exists() else ""
        if expected != actual:
            errors.append("V13: mvp-issue-breakdown.md out of sync (run: gen-md)")

    # V14 size-weight single source of truth
    if weights != SIZES_DEFAULT:
        errors.append(f"V14: size_weights_days {weights} disagrees with code default "
                      f"{SIZES_DEFAULT} — reconcile (no silent drift)")

    # V15 empty epics
    future = set(data.get("future_epics", []))
    used_epics = {i["epic"] for i in issues}
    for ep in data["epics"]:
        if ep not in used_epics and ep not in future:
            errors.append(f"V15: epic {ep} has zero issues and is not a declared future_epic")

    # V16 non_gating reasons
    for ng, reason in non_gating.items():
        if not isinstance(reason, str) or not reason.strip():
            errors.append(f"V16: non_gating {ng} needs a non-empty reason")

    # report
    counts = {m: 0 for m in morder}
    for i in issues:
        counts[i["milestone"]] += 1
    if verbose:
        print(f"issues: {len(issues)}  per-milestone: "
              + " ".join(f"{m}={counts[m]}" for m in morder))
        if not cyclic:
            print(f"critical-path (computed): {cp_count}")
    if errors:
        for e in errors:
            print(f"FAIL {e}")
        print(f"\nRESULT: FAIL ({len(errors)} error(s))")
        return 1
    if verbose:
        print("\nRESULT: PASS (V1–V16 all green)")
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
        out, current = [], None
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


def stats_cmd():
    data = load()
    s = compute_stats(data, index(data))
    print(f"issues:          {s['issues']}")
    print("per_milestone:   " + " ".join(f"{m}={s['per_milestone'][m]}" for m in data["milestone_order"]))
    print("per_size:        " + " ".join(f"{k}={v}" for k, v in sorted(s["per_size"].items())))
    print(f"invariant:       {s['invariant']}")
    print(f"critical_path:   {s['critical_path']}")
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
    if cmd == "stats":
        return stats_cmd()
    print(f"unknown command: {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
