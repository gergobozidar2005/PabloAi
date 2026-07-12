#!/usr/bin/env python3
"""Module-boundary lint for the PabloAI monorepo.

Repository DEVELOPMENT tooling — not PabloAI production code. No third-party
dependencies (pure standard library).

Enforces the repository-layout rule from
docs/architecture/25-developer-experience.md#251-repository-layout:

    "a lint rule forbids cross-module imports of internals
    (only contracts/public APIs)"

Rule (mechanical, AST-based; no import statements are ever executed):

  Let MODULES = the set of top-level PabloAI Python packages: any repo-root
  directory containing an __init__.py, auto-discovered at run time (never
  hard-coded, so the check can't silently drift from the real tree).

  For every `import X` / `from X import Y` statement in every *.py file that
  lives under a MODULES directory, resolve the dotted root of X, call it
  `root`, and classify:

    - root not in MODULES           -> stdlib/third-party import; ignored.
    - relative import (`from . import x`) -> always within the same package;
                                       ignored.
    - root == the file's own module -> same-module import; ALLOWED (a
                                       module's own internals are exactly
                                       that module's business).
    - root == "contracts"           -> ALLOWED at any depth. The narrow
                                       waist (docs/architecture/12-core-
                                       contracts.md) is fully public by
                                       architectural design; every module is
                                       meant to depend on it freely.
    - root in MODULES, root is some
      OTHER module, root != "contracts"
                                     -> ALLOWED only if the import targets
                                       that module's package root directly
                                       (`import root` or
                                       `from root import Y`), i.e. depth 0.
                                       Any deeper path (`root.sub...`) reaches
                                       into another module's internals and is
                                       a VIOLATION.

This is the "only /contracts and public module APIs are importable" rule: a
module's public API is exactly what is reachable at its package root; any
submodule is by convention that module's private implementation detail.

Usage:
    python3 tools/check_module_boundaries.py             # scan repo root
    python3 tools/check_module_boundaries.py --root DIR  # scan a different root
"""
from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Violation:
    file: Path
    line: int
    imported: str
    own_module: str

    def __str__(self) -> str:
        return (
            f"{self.file}:{self.line}: forbidden cross-module import of "
            f"internal path '{self.imported}' from module '{self.own_module}' "
            f"(only 'contracts' and other modules' top-level public API are "
            f"importable)"
        )


def discover_modules(root: Path) -> set[str]:
    """Top-level PabloAI Python packages: any root-level dir with an __init__.py."""
    return {
        p.name
        for p in root.iterdir()
        if p.is_dir() and (p / "__init__.py").is_file()
    }


def _import_roots(node: ast.stmt) -> list[tuple[str, int]]:
    """Return [(dotted_path, lineno), ...] for the module(s) an import touches."""
    if isinstance(node, ast.Import):
        return [(alias.name, node.lineno) for alias in node.names]
    if isinstance(node, ast.ImportFrom):
        if node.level and node.level > 0:
            return []  # relative import: always resolves within the same package
        if node.module is None:
            return []
        return [(node.module, node.lineno)]
    return []


def check_file(path: Path, own_module: str, modules: set[str]) -> list[Violation]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    violations: list[Violation] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        for dotted, lineno in _import_roots(node):
            parts = dotted.split(".")
            root = parts[0]
            if root not in modules:
                continue
            if root == own_module:
                continue
            if root == "contracts":
                continue
            if len(parts) > 1:
                violations.append(Violation(path, lineno, dotted, own_module))
    return violations


def scan(repo_root: Path) -> list[Violation]:
    modules = discover_modules(repo_root)
    violations: list[Violation] = []
    for module in sorted(modules):
        module_dir = repo_root / module
        for py_file in sorted(module_dir.rglob("*.py")):
            violations.extend(check_file(py_file, module, modules))
    return violations


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="repository root to scan (defaults to the repo containing this script)",
    )
    args = parser.parse_args()

    violations = scan(args.root)
    if violations:
        for v in violations:
            print(f"FAIL {v}")
        print(f"\nRESULT: FAIL ({len(violations)} module-boundary violation(s))")
        return 1
    print("RESULT: PASS (no cross-module internal imports found)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
