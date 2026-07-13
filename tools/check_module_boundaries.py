#!/usr/bin/env python3
"""Module-boundary lint for the PabloAI monorepo.

Repository DEVELOPMENT tooling — not PabloAI production code. No third-party
dependencies (pure standard library). No import statements are ever executed;
all analysis is static (AST parsing + filesystem existence checks only).

Enforces the repository-layout rule from
docs/architecture/25-developer-experience.md#251-repository-layout:

    "a lint rule forbids cross-module imports of internals
    (only contracts/public APIs)"

Rule:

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
                                       architectural design.
    - root in MODULES, root is some
      OTHER module, root != "contracts":
        * `import root.sub...`  or  `from root.sub... import Y`
          (the dotted path already reaches past the package root)
                                     -> VIOLATION: reaches another module's
                                       internals directly.
        * `from root import name1, name2, ...` (package-root depth):
          each `nameN` is checked individually:
            - if `<root>/<nameN>.py` or `<root>/<nameN>/__init__.py` exists
              on disk (nameN is a real submodule/subpackage) AND nameN is
              not "explicitly exposed" by `<root>/__init__.py`
                                     -> VIOLATION: this is Python's package-
                                       import fallback silently reaching a
                                       private submodule through `from
                                       root import <submodule-name>` syntax.
            - otherwise             -> ALLOWED (a genuine public symbol, or
                                       a name that isn't a submodule at all).
        * `from root import *`      -> VIOLATION: cannot be statically
                                       verified safe (star-imports may pull
                                       in unexported submodule names
                                       depending on __all__ / __init__
                                       content), so this form is always
                                       rejected for cross-module imports.

  "Explicitly exposed" (the definition of a module's public API surface),
  determined by exposed_names() below, purely statically:
    1. If <module>/__init__.py defines a top-level `__all__` as a list/tuple
       of string literals, exactly those names are exposed; OR
    2. Otherwise, every name bound at __init__.py's TOP LEVEL (not nested in
       any if/try/function/class) via `import N`, `import X as N`,
       `from anywhere import N` / `from anywhere import X as N` (including
       relative re-exports like `from . import submodule`), a top-level
       assignment (`N = ...` / `N: T = ...`), or a top-level `def N`/`class N`.

  __init__.py is only ever parsed (ast.parse), never executed.

Malformed Python: a file that fails to parse produces a structured parse
error (file, line if available, message) rather than crashing the run; the
overall run still fails (exit 1), but scanning continues for other files.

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
            f"(only 'contracts' and other modules' explicitly exposed public "
            f"API are importable)"
        )


def discover_modules(root: Path) -> set[str]:
    """Top-level PabloAI Python packages: any root-level dir with an __init__.py."""
    return {
        p.name
        for p in root.iterdir()
        if p.is_dir() and (p / "__init__.py").is_file()
    }


def exposed_names(init_file: Path) -> set[str]:
    """Static definition of a package's "explicitly exposed" public API.

    See the module docstring for the exact definition. Pure AST inspection;
    init_file is parsed, never executed. Returns an empty set if the file is
    missing or fails to parse (fail closed: nothing is exposed, so any
    submodule-shaped import from it is flagged rather than silently allowed).
    """
    if not init_file.is_file():
        return set()
    try:
        tree = ast.parse(init_file.read_text(encoding="utf-8"), filename=str(init_file))
    except SyntaxError:
        return set()

    all_literal: list[str] | None = None
    bound: set[str] = set()

    for node in tree.body:  # top level ONLY — see module docstring
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    if target.id == "__all__" and isinstance(node.value, (ast.List, ast.Tuple)):
                        all_literal = [
                            elt.value
                            for elt in node.value.elts
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                        ]
                    else:
                        bound.add(target.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            bound.add(node.target.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                bound.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    bound.add(alias.asname or alias.name)

    if all_literal is not None:
        return set(all_literal)
    return bound


def _is_submodule(repo_root: Path, module: str, name: str) -> bool:
    base = repo_root / module / name
    return base.with_suffix(".py").is_file() or (base / "__init__.py").is_file()


def _alias_lineno(alias: ast.alias, node: ast.stmt) -> int:
    # ast.alias gained lineno/col_offset in Python 3.10; fall back to the
    # enclosing statement's line on older interpreters (README states >= 3.9).
    return getattr(alias, "lineno", node.lineno)


def check_file(
    path: Path,
    own_module: str,
    modules: set[str],
    repo_root: Path,
    exposed_cache: dict[str, set[str]],
) -> tuple[list[Violation], list[str]]:
    """Returns (violations, parse_errors) for one file. Never raises."""
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as e:
        location = f"{path}:{e.lineno if e.lineno is not None else '?'}"
        return [], [f"{location}: cannot parse (syntax error): {e.msg}"]

    violations: list[Violation] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                root = parts[0]
                if root not in modules or root == own_module or root == "contracts":
                    continue
                if len(parts) > 1:
                    violations.append(
                        Violation(path, _alias_lineno(alias, node), alias.name, own_module)
                    )

        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                continue  # relative import: always resolves within the same package
            if node.module is None:
                continue
            parts = node.module.split(".")
            root = parts[0]
            if root not in modules or root == own_module or root == "contracts":
                continue

            if len(parts) > 1:
                # from root.sub[...] import Y -- already reaches past the
                # package root; always a violation regardless of Y.
                for alias in node.names:
                    violations.append(
                        Violation(path, _alias_lineno(alias, node), node.module, own_module)
                    )
                continue

            # depth 0: from root import name1, name2, ...
            exposed = exposed_cache.setdefault(
                root, exposed_names(repo_root / root / "__init__.py")
            )
            for alias in node.names:
                if alias.name == "*":
                    violations.append(
                        Violation(path, _alias_lineno(alias, node), f"{root}.*", own_module)
                    )
                    continue
                if _is_submodule(repo_root, root, alias.name) and alias.name not in exposed:
                    violations.append(
                        Violation(
                            path,
                            _alias_lineno(alias, node),
                            f"{root}.{alias.name}",
                            own_module,
                        )
                    )
    return violations, []


def scan(repo_root: Path) -> tuple[list[Violation], list[str]]:
    """Returns (violations, parse_errors) across the whole repo tree."""
    modules = discover_modules(repo_root)
    exposed_cache: dict[str, set[str]] = {}
    violations: list[Violation] = []
    parse_errors: list[str] = []
    for module in sorted(modules):
        module_dir = repo_root / module
        for py_file in sorted(module_dir.rglob("*.py")):
            v, e = check_file(py_file, module, modules, repo_root, exposed_cache)
            violations.extend(v)
            parse_errors.extend(e)
    return violations, parse_errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="repository root to scan (defaults to the repo containing this script)",
    )
    args = parser.parse_args()

    violations, parse_errors = scan(args.root)
    failed = False
    if parse_errors:
        failed = True
        for e in parse_errors:
            print(f"ERROR {e}")
    if violations:
        failed = True
        for v in violations:
            print(f"FAIL {v}")
    if failed:
        print(
            f"\nRESULT: FAIL ({len(violations)} module-boundary violation(s), "
            f"{len(parse_errors)} unparseable file(s))"
        )
        return 1
    print("RESULT: PASS (no cross-module internal imports found)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
