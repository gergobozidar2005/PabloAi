#!/usr/bin/env python3
"""Fixture-based self-tests for tools/program-validator.py.

Repository delivery tooling — not PabloAI production code. No app runtime deps.

Each negative test mutates a copy of the real manifest, points the validator at
the temp copy (real repo ROOT so spec-anchor files still resolve), runs
`validate`, and asserts the expected gate (Vn) fires. Run:

    python3 tools/test_program_validator.py     # stdlib runner, exit 0 on pass
    pytest tools/test_program_validator.py       # if pytest is installed
"""

import copy
import importlib.util
import io
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SPEC = importlib.util.spec_from_file_location("pv", HERE / "program-validator.py")
pv = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pv)

REAL_MANIFEST = ROOT / "docs" / "program" / "mvp-issues.yaml"


def run_validate_on(data, breakdown_text=None, sync_md=True):
    """Write `data` to a temp manifest, optionally a synced/explicit breakdown,
    point the validator at them, run validate(), return (exit_code, stdout)."""
    with tempfile.TemporaryDirectory() as td:
        mpath = Path(td) / "manifest.yaml"
        bpath = Path(td) / "breakdown.md"
        mpath.write_text(yaml.safe_dump(data, sort_keys=False))
        # produce a breakdown so V13 doesn't fire unless the test targets it
        if breakdown_text is not None:
            bpath.write_text(breakdown_text)
        elif sync_md:
            by_id = pv.index(data)
            order, cyclic = pv.topo_sort(data["issues"], by_id)
            if not cyclic:
                cp = pv.compute_cp(data, by_id, order)[0]
                for it in data["issues"]:
                    it["critical_path"] = it["id"] in cp
                mpath.write_text(yaml.safe_dump(data, sort_keys=False))
                bpath.write_text(pv.gen_markdown(data, by_id, len(cp)))
            else:
                bpath.write_text("")
        else:
            bpath.write_text("")
        old_m, old_b = pv.MANIFEST, pv.BREAKDOWN
        pv.MANIFEST, pv.BREAKDOWN = mpath, bpath
        try:
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = pv.validate(verbose=False)
            return rc, buf.getvalue()
        finally:
            pv.MANIFEST, pv.BREAKDOWN = old_m, old_b


def load_real():
    return yaml.safe_load(REAL_MANIFEST.read_text())


# ─────────────────────────── slugger unit tests ───────────────────────────
def test_github_slug_known_headings():
    assert pv.github_slug("12.8 Contract 3 — `Agent`  (+ `MemoryStore`, `EventBus`)") \
        == "128-contract-3--agent---memorystore-eventbus"
    assert pv.github_slug("23.6 Acceptance thresholds (concrete defaults)") \
        == "236-acceptance-thresholds-concrete-defaults"
    assert pv.github_slug("12.1 Notation & shared conventions") \
        == "121-notation--shared-conventions"


def test_duplicate_heading_slug_suffixing():
    md = ROOT / "docs" / "architecture" / "12-core-contracts.md"
    slugs = pv.heading_slugs(md)
    assert "128-contract-3--agent---memorystore-eventbus" in slugs


# ─────────────────────────── happy path ───────────────────────────
def test_real_manifest_passes():
    old_m, old_b = pv.MANIFEST, pv.BREAKDOWN
    try:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = pv.validate(verbose=False)
        assert rc == 0, buf.getvalue()
    finally:
        pv.MANIFEST, pv.BREAKDOWN = old_m, old_b


# ─────────────────────────── 8 required negative fixtures ───────────────────
def test_missing_dependency():
    d = load_real()
    d["issues"][5]["dependencies"] = ["EP-99.9"]  # nonexistent
    rc, out = run_validate_on(d, sync_md=False)
    assert rc == 1 and "V4" in out, out


def test_dependency_cycle():
    d = load_real()
    by = {i["id"]: i for i in d["issues"]}
    by["EP-02.1"]["dependencies"] = ["EP-02.2"]  # EP-02.2 -> EP-02.1 already
    rc, out = run_validate_on(d, sync_md=False)
    assert rc == 1 and "V5" in out, out


def test_missing_spec_file():
    d = load_real()
    d["issues"][0]["spec_anchors"] = ["docs/architecture/99-does-not-exist.md#x"]
    rc, out = run_validate_on(d)
    assert rc == 1 and "V11" in out, out


def test_valid_file_invalid_fragment():
    d = load_real()
    d["issues"][0]["spec_anchors"] = \
        ["docs/architecture/12-core-contracts.md#this-heading-does-not-exist"]
    rc, out = run_validate_on(d)
    assert rc == 1 and "V11" in out, out


def test_issue_not_connected_to_exit():
    d = load_real()
    # Explicit M0 exit that transitively excludes EP-01.6 (nothing depends on it)
    d["milestone_exit_dependencies"] = {"M0": ["EP-01.4"]}
    rc, out = run_validate_on(d)
    assert rc == 1 and "V8" in out and "EP-01.6" in out, out


def test_duplicate_dependency_ids():
    d = load_real()
    d["issues"][10]["dependencies"] = ["EP-02.1", "EP-02.1"]
    rc, out = run_validate_on(d, sync_md=False)
    assert rc == 1 and "V2" in out, out


def test_size_weight_drift():
    d = load_real()
    d["size_weights_days"] = {"XS": 0.5, "S": 1, "M": 3, "L": 5}  # M drifted 2.5->3
    rc, out = run_validate_on(d)
    assert rc == 1 and "V14" in out, out


def test_generated_markdown_drift():
    d = load_real()
    rc, out = run_validate_on(d, breakdown_text="stale content that does not match")
    assert rc == 1 and "V13" in out, out


# extra: empty MVP epic not declared future
def test_accidental_empty_epic():
    d = load_real()
    d["epics"]["EP-99"] = "Ghost epic"
    rc, out = run_validate_on(d)
    assert rc == 1 and "V15" in out, out


def _all_tests():
    return [(n, g) for n, g in sorted(globals().items())
            if n.startswith("test_") and callable(g)]


if __name__ == "__main__":
    failures = 0
    for name, fn in _all_tests():
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as e:
            failures += 1
            print(f"FAIL {name}: {e}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            print(f"ERROR {name}: {type(e).__name__}: {e}")
    total = len(_all_tests())
    print(f"\n{total - failures}/{total} passed")
    sys.exit(1 if failures else 0)
