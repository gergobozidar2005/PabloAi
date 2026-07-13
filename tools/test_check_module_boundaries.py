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
    violations, parse_errors = cmb.scan(ROOT)
    assert violations == [], f"unexpected violations in the real tree: {violations}"
    assert parse_errors == [], f"unexpected parse errors in the real tree: {parse_errors}"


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
        violations, errors = cmb.scan(root)
        assert errors == []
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
        violations, errors = cmb.scan(root)
        assert errors == []
        assert len(violations) == 1, violations
        assert violations[0].imported == "core.engine.deep"


def test_seeded_violation_from_import_unexported_submodule_is_caught():
    """Required Fix 1: `from core import engine` must be rejected when
    `engine` is a real submodule that core/__init__.py does not explicitly
    expose — this is CPython's package-import fallback silently reaching a
    private submodule, and previously bypassed the checker entirely."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")  # engine NOT exposed
        _write(root, "core/engine.py", "X = 1\n")
        _write(root, "agents/__init__.py", "")
        _write(root, "agents/planner.py", "from core import engine\n")
        violations, errors = cmb.scan(root)
        assert errors == []
        assert len(violations) == 1, violations
        assert violations[0].imported == "core.engine"
        assert violations[0].own_module == "agents"


def test_compound_from_import_rejects_only_private_submodule():
    """`from core import PublicType, engine` must reject exactly the
    submodule access (`engine`) and allow the genuine symbol (`PublicType`)."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "PublicType = object\n")
        _write(root, "core/engine.py", "X = 1\n")
        _write(root, "agents/__init__.py", "")
        _write(root, "agents/planner.py", "from core import PublicType, engine\n")
        violations, errors = cmb.scan(root)
        assert errors == []
        assert len(violations) == 1, violations
        assert violations[0].imported == "core.engine"


def test_seeded_violation_nested_inside_function_is_caught():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")
        _write(root, "agents/__init__.py", "")
        _write(
            root,
            "agents/planner.py",
            "def f():\n    from core.engine import Service\n    return Service\n",
        )
        violations, errors = cmb.scan(root)
        assert errors == []
        assert len(violations) == 1, violations
        assert violations[0].imported == "core.engine"


def test_aliased_submodule_from_import_still_caught():
    """Aliasing (`from core import engine as e`) must not bypass detection —
    the real imported target is `engine`, regardless of the local alias."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")
        _write(root, "core/engine.py", "X = 1\n")
        _write(root, "agents/__init__.py", "")
        _write(root, "agents/planner.py", "from core import engine as e\n")
        violations, errors = cmb.scan(root)
        assert errors == []
        assert len(violations) == 1, violations
        assert violations[0].imported == "core.engine"


def test_star_import_from_another_module_is_rejected():
    """from core import * cannot be statically verified safe (it may pull in
    unexported submodule names depending on __all__/__init__ content), so it
    is always rejected for cross-module imports. Beyond the literal required
    fix list, but directly adjacent — closes the same class of gap."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")
        _write(root, "agents/__init__.py", "")
        _write(root, "agents/planner.py", "from core import *\n")
        violations, errors = cmb.scan(root)
        assert errors == []
        assert len(violations) == 1, violations
        assert violations[0].imported == "core.*"


# ─────────────────────────── allowed patterns (boundary precision) ─────────
def test_allowed_public_root_import_from_another_module():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")
        _write(root, "agents/__init__.py", "")
        _write(root, "agents/planner.py", "from core import Something\nimport core\n")
        assert cmb.scan(root) == ([], [])


def test_allowed_explicit_symbol_defined_in_init():
    """A genuine public symbol defined directly in __init__.py (not shadowed
    by a same-named submodule file) is allowed."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "class PublicType:\n    pass\n")
        _write(root, "agents/__init__.py", "")
        _write(root, "agents/planner.py", "from core import PublicType\n")
        assert cmb.scan(root) == ([], [])


def test_allowed_explicitly_reexported_submodule():
    """A submodule that IS explicitly re-exported by __init__.py (e.g. via
    `from . import engine`) follows the documented public-API rule and is
    allowed, even though `engine` is also a real submodule file."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "from . import engine\n")
        _write(root, "core/engine.py", "X = 1\n")
        _write(root, "agents/__init__.py", "")
        _write(root, "agents/planner.py", "from core import engine\n")
        assert cmb.scan(root) == ([], [])


def test_allowed_explicitly_reexported_via_all():
    """__all__ = ["engine"] is an equally valid, and takes precedence,
    definition of the exposed public API."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "__all__ = ['engine']\n")
        _write(root, "core/engine.py", "X = 1\n")
        _write(root, "agents/__init__.py", "")
        _write(root, "agents/planner.py", "from core import engine\n")
        assert cmb.scan(root) == ([], [])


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
        assert cmb.scan(root) == ([], [])


def test_allowed_same_module_deep_import():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")
        _write(root, "core/engine.py", "X = 1\n")
        _write(root, "core/planner.py", "from core.engine import X\n")
        assert cmb.scan(root) == ([], [])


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
        assert cmb.scan(root) == ([], [])


def test_stdlib_and_third_party_imports_ignored():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")
        _write(root, "core/engine.py", "import os\nimport yaml\nfrom pathlib import Path\n")
        assert cmb.scan(root) == ([], [])


# ─────────────────────────── malformed Python (required) ───────────────────
def test_malformed_python_file_produces_structured_failure_not_crash():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")
        _write(root, "agents/__init__.py", "")
        _write(root, "agents/broken.py", "def f(:\n    this is not valid python\n")
        violations, errors = cmb.scan(root)  # must not raise
        assert violations == []
        assert len(errors) == 1, errors
        assert "broken.py" in errors[0]
        assert "syntax error" in errors[0].lower()


def test_syntax_error_attribution_includes_file_and_line():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "agents/__init__.py", "")
        _write(root, "agents/broken.py", "x = 1\ndef f(:\n    pass\n")
        violations, errors = cmb.scan(root)
        assert violations == []
        assert len(errors) == 1
        assert str(root / "agents" / "broken.py") in errors[0]
        assert ":2:" in errors[0]  # the syntax error is on line 2


def test_malformed_file_does_not_block_scanning_other_files():
    """Scanning must continue past a malformed file (required: 'continue
    scanning other files where practical')."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")
        _write(root, "agents/__init__.py", "")
        _write(root, "agents/broken.py", "def f(:\n    pass\n")
        _write(root, "agents/planner.py", "from core.engine import Something\n")
        violations, errors = cmb.scan(root)
        assert len(errors) == 1
        assert len(violations) == 1
        assert violations[0].imported == "core.engine"


# ─────────────────────────── attribution precision (required) ──────────────
def test_violation_attribution_includes_correct_file_and_line():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _write(root, "core/__init__.py", "")
        _write(root, "agents/__init__.py", "")
        _write(
            root,
            "agents/planner.py",
            "x = 1\ny = 2\nfrom core.engine import Something\n",
        )
        violations, errors = cmb.scan(root)
        assert errors == []
        assert len(violations) == 1
        v = violations[0]
        assert v.file == root / "agents" / "planner.py"
        assert v.line == 3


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
