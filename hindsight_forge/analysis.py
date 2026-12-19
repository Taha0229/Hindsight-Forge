"""Step 6: compare S₀ and S₁ in code (no LLM) and drop noise.

Python files are compared by syntax tree, so formatting-only edits fall away; other
files are compared as text, so only whitespace-only edits fall away.
"""

import ast
import re
from pathlib import Path

DIFF_FILE = re.compile(r"^diff --git a/(\S+) b/(\S+)$", re.M)
NOISE = re.compile(r"(__pycache__/|\.pyc$|\.pyo$|\.orig$|\.rej$|~$)")


def changed_files(patch: str) -> list[str]:
    return sorted({b for _, b in DIFF_FILE.findall(patch)})


def _symbols(source: str) -> dict[str, tuple[str, str]]:
    """qualified name -> (tree dump without positions, signature) for functions and classes."""
    table: dict[str, tuple[str, str]] = {}

    def walk(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = f"{prefix}{child.name}"
                if isinstance(child, ast.ClassDef):
                    bases = ", ".join(ast.unparse(b) for b in child.bases)
                    signature = f"class {child.name}({bases})"
                else:
                    signature = f"def {child.name}({ast.unparse(child.args)})"
                table[name] = (ast.dump(child, include_attributes=False), signature)
                walk(child, f"{name}.")

    walk(ast.parse(source), "")
    return table


def _module_level(source: str) -> str:
    tree = ast.parse(source)
    tree.body = [n for n in tree.body if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    return ast.dump(tree, include_attributes=False)


def changed_symbols(before: str, after: str) -> tuple[list[str], list[str], list[str], bool]:
    """Added, removed and changed functions and classes (innermost only), and whether module-level
    code changed. Raises SyntaxError when either version does not parse."""
    old, new = _symbols(before), _symbols(after)
    changed = [name for name in sorted(old.keys() & new.keys())
               if old[name][0] != new[name][0] and not any(
                   other.startswith(f"{name}.") and old.get(other, (None,))[0] != new.get(other, (None,))[0]
                   for other in new)]
    return sorted(new.keys() - old.keys()), sorted(old.keys() - new.keys()), changed, \
        _module_level(before) != _module_level(after)


def _read(root: Path, path: str) -> str:
    return (root / path).read_text() if (root / path).exists() else ""


def analyze(s0_dir: Path, s1_dir: Path, patch: str) -> tuple[str, list[str]]:
    """A readable report of what changed, and the files whose change is real (not noise)."""
    lines, real = [], []
    for path in changed_files(patch):
        if NOISE.search(path):
            lines.append(f"- {path}: noise, ignored")
            continue
        before, after = _read(s0_dir, path), _read(s1_dir, path)
        if not path.endswith(".py"):
            if before.split() == after.split():
                lines.append(f"- {path}: whitespace only, ignored")
                continue
            real.append(path)
            lines.append(f"- {path}: changed (not Python, compared as text)")
            continue
        try:
            added, removed, changed, module_changed = changed_symbols(before, after)
            old, new = _symbols(before), _symbols(after)
        except SyntaxError as e:
            real.append(path)
            lines.append(f"- {path}: does not parse ({e})")
            continue
        if not (added or removed or changed or module_changed):
            lines.append(f"- {path}: formatting or comments only, ignored")
            continue

        real.append(path)
        lines.append(f"- {path}:")
        for name in added:
            lines.append(f"    - added `{name}`: `{new[name][1]}`")
        for name in removed:
            lines.append(f"    - removed `{name}`")
        for name in changed:
            change = (f"`{old[name][1]}` -> `{new[name][1]}`" if old[name][1] != new[name][1]
                      else "body changed, same signature")
            lines.append(f"    - changed `{name}`: {change}")
        if module_changed:
            lines.append("    - module-level code changed (imports, constants or assignments)")
    return "\n".join(lines), real


def changed_units(s0_dir: Path, s1_dir: Path, files: list[str]) -> list[tuple[str, str]]:
    """What a change touches, as (file, symbol): Python functions and classes added, removed or
    changed (symbol "" for module-level code); other files whole (symbol "")."""
    units = []
    for path in files:
        if not path.endswith(".py"):
            units.append((path, ""))
            continue
        try:
            added, removed, changed, module_changed = changed_symbols(_read(s0_dir, path), _read(s1_dir, path))
        except SyntaxError:
            units.append((path, ""))
            continue
        units += [(path, name) for name in [*added, *removed, *changed]]
        if module_changed:
            units.append((path, ""))
    return units
