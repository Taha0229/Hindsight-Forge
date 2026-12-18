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


def analyze(s0_dir: Path, s1_dir: Path, patch: str) -> tuple[str, list[str]]:
    """A readable report of what changed, and the files whose change is real (not noise)."""
    lines, real = [], []
    for path in changed_files(patch):
        if NOISE.search(path):
            lines.append(f"- {path}: noise, ignored")
            continue
        before = (s0_dir / path).read_text() if (s0_dir / path).exists() else ""
        after = (s1_dir / path).read_text() if (s1_dir / path).exists() else ""
        if not path.endswith(".py"):
            if before.split() == after.split():
                lines.append(f"- {path}: whitespace only, ignored")
                continue
            real.append(path)
            lines.append(f"- {path}: changed (not Python, compared as text)")
            continue
        try:
            old, new = _symbols(before), _symbols(after)
            same_module = _module_level(before) == _module_level(after)
        except SyntaxError as e:
            real.append(path)
            lines.append(f"- {path}: does not parse ({e})")
            continue
        if old == new and same_module:
            lines.append(f"- {path}: formatting or comments only, ignored")
            continue

        real.append(path)
        lines.append(f"- {path}:")
        for name in sorted(new.keys() - old.keys()):
            lines.append(f"    - added `{name}`: `{new[name][1]}`")
        for name in sorted(old.keys() - new.keys()):
            lines.append(f"    - removed `{name}`")
        for name in sorted(old.keys() & new.keys()):
            if old[name][0] != new[name][0] and not any(
                other.startswith(f"{name}.") and old.get(other, (None,))[0] != new.get(other, (None,))[0]
                for other in new
            ):
                change = (f"`{old[name][1]}` -> `{new[name][1]}`" if old[name][1] != new[name][1]
                          else "body changed, same signature")
                lines.append(f"    - changed `{name}`: {change}")
        if not same_module:
            lines.append("    - module-level code changed (imports, constants or assignments)")
    return "\n".join(lines), real
