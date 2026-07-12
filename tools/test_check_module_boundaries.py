#!/usr/bin/env python3
"""Self-tests for tools/check_module_boundaries.py.

Repository DEVELOPMENT tooling — not PabloAI production code. No third-party
dependencies.

Satisfies the EP-01.1 testing requirement: "lint self-test with a seeded
violation." Run:

    python3 tools/test_check_module_boundaries.py     # stdlib runner, exit 0 = pass
    pytest tools/test_check_module_boundaries.py        # if pytest is installed
"""
import importlib.util
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SPEC = importlib.util.spec_from_file_location(
    "cmb", HERE / "check_module_boundaries.py"
)
cmb = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = cmb  # required so @dataclass can resolve cmb.__module__
SPEC.loader.exec_module(cmb)


def _write(root: Path, rel: str, content: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)


# ─────────────────────────── happy path against the real tree ──────────────
def test_real_repo_tree_has_zero_violations():
    violations = cmb.scan(ROOT)
    assert violations == [], f"unexpected violations in the real tree: {violations}"


def test_discover_modules_matches_section_251():
    modules = cmb.discover_modules(ROOT)
    expected = {
        "contracts", "core", "agents", "tools", "providers", "memory",
        "knowledge", "platform", "api", "events", "prompts", "evals", "sdk",
    }
    assert modules == expected, modules


# ─────────────────────────── seeded violations (required) ──────────────────
def test_seeded_violation_from_import_deep_cross_module_is_caught():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")
        _write(root, "agents/__init__.py", "")
        _write(root, "contracts/__init__.py", "")
        _write(root, "agents/planner.py", "from core.engine import Something\n")
        violations = cmb.scan(root)
        assert len(violations) == 1, violations
        v = violations[0]
        assert v.imported == "core.engine"
        assert v.own_module == "agents"
        assert "forbidden cross-module import" in str(v)


def test_seeded_violation_plain_import_statement_deep_form_is_caught():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")
        _write(root, "agents/__init__.py", "")
        _write(root, "agents/planner.py", "import core.engine.deep\n")
        violations = cmb.scan(root)
        assert len(violations) == 1, violations
        assert violations[0].imported == "core.engine.deep"


# ─────────────────────────── allowed patterns (boundary precision) ─────────
def test_allowed_public_root_import_from_another_module():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")
        _write(root, "agents/__init__.py", "")
        _write(root, "agents/planner.py", "from core import Something\nimport core\n")
        assert cmb.scan(root) == []


def test_allowed_contracts_deep_import_always_public():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "contracts/__init__.py", "")
        _write(root, "agents/__init__.py", "")
        _write(
            root,
            "agents/planner.py",
            "from contracts.model_provider import ModelProvider\n",
        )
        assert cmb.scan(root) == []


def test_allowed_same_module_deep_import():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")
        _write(root, "core/engine.py", "X = 1\n")
        _write(root, "core/planner.py", "from core.engine import X\n")
        assert cmb.scan(root) == []


def test_allowed_relative_import_within_own_package():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")
        _write(root, "core/sub/__init__.py", "")
        _write(
            root,
            "core/sub/thing.py",
            "from . import other\nfrom .. import engine\n",
        )
        assert cmb.scan(root) == []


def test_stdlib_and_third_party_imports_ignored():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")
        _write(root, "core/engine.py", "import os\nimport yaml\nfrom pathlib import Path\n")
        assert cmb.scan(root) == []


def _all_tests():
    return [
        (n, g)
        for n, g in sorted(globals().items())
        if n.startswith("test_") and callable(g)
    ]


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
