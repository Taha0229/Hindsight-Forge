"""Breadth and depth of a feature, measured on its source patch (no LLM).

Breadth is how much code the feature spans: source files changed (each with at least MIN_FILE_LINES
changed lines of code, so a one-line edit in many files doesn't count as breadth), and lines changed
(added plus removed; blank and comment lines are not counted).

Depth is how far down the target's code layers it goes. A target lists its layers in its target file
(`[scope.interface]`, `[scope.middle]`, `[scope.core]`): file globs from the repository root, or
`file::Name` for a Python class, function or method. Each changed function (Python) or file (other
languages) belongs to the layer of the most specific (longest) entry it matches; code no entry
matches is in the middle. The depth a change reaches:
  0  only the public interface
  1  code below the interface (the middle layer or the core)
  2  the core
  3  both the public interface and the core
"""

from fnmatch import fnmatch
from pathlib import Path

from hindsight_forge.analysis import DIFF_FILE, NOISE, changed_units
from hindsight_forge.config import BREADTH_LEVELS, DEPTH_LEVELS
from hindsight_forge.languages import language_of
from hindsight_forge.states import Target

LAYERS = ("interface", "middle", "core")  # from the top down
MIN_FILE_LINES = 3  # a file counts toward breadth with at least this many changed lines of code

DEPTH_RULES = {
    1: "change code below the public interface (in the middle layer or the core)",
    2: "change code in the core layer",
    3: "change both the public interface and the core layer, so the feature runs from what users call "
       "down to the core",
}


def parse_breadth(value: str | int, target: Target) -> tuple[int, int]:
    """A breadth setting (a level 0-3, or "files=N,lines=M") as (source files, lines changed)."""
    text = str(value).strip() or "0"
    if text.isdigit():
        level = int(text)
        if level == 3:
            return target.scope.max_files, target.scope.max_lines
        if level not in BREADTH_LEVELS:
            raise ValueError(f"breadth level must be 0-3, got {level}")
        return BREADTH_LEVELS[level]
    numbers = {}
    for item in filter(None, (i.strip() for i in text.split(","))):
        key, sep, number = (part.strip() for part in item.partition("="))
        if not sep or key not in ("files", "lines") or not number.isdigit():
            raise ValueError(f'expected a level 0-3 or "files=N,lines=M", got {value!r}')
        numbers[key] = int(number)
    return numbers.get("files", 0), numbers.get("lines", 0)


def check_depth(depth: int, target: Target) -> None:
    if depth not in DEPTH_LEVELS:
        raise ValueError(f"depth must be one of {DEPTH_LEVELS}, got {depth}")
    if depth >= 2 and not target.scope.core.paths:
        raise ValueError(f"--depth {depth} needs the core layer: add [scope.core] paths to targets/{target.name}.toml")
    if depth == 3 and not target.scope.interface.paths:
        raise ValueError(f"--depth 3 needs the interface layer: add [scope.interface] paths to "
                         f"targets/{target.name}.toml")


def _matches(entry: str, path: str, symbol: str) -> bool:
    file_glob, _, name = entry.partition("::")
    if not fnmatch(path, file_glob):
        return False
    return not name or symbol == name or symbol.startswith(f"{name}.")


def layer_of(path: str, symbol: str, target: Target) -> str:
    """The layer a changed unit belongs to: the most specific (longest) matching entry wins."""
    best, best_key = "middle", (-1, 0)
    for rank, layer in enumerate(LAYERS):
        for entry in getattr(target.scope, layer).paths:
            if _matches(entry, path, symbol):
                key = (len(entry.replace("*", "")), rank)  # longest first; a tie goes to the deeper layer
                if key > best_key:
                    best, best_key = layer, key
    return best


def depth_reached(layers: set[str]) -> int:
    if {"interface", "core"} <= layers:
        return 3
    if "core" in layers:
        return 2
    return 1 if "middle" in layers else 0


def code_lines(patch: str, target: Target) -> dict[str, int]:
    """Changed lines per source file: added plus removed, without blank and comment lines."""
    comments = language_of(target).comment_prefixes
    counts: dict[str, int] = {}
    path = None
    for line in patch.splitlines():
        header = DIFF_FILE.match(line)
        if header:
            path = None if NOISE.search(header.group(2)) else header.group(2)
            continue
        if path is None or line.startswith(("+++", "---")) or line[:1] not in ("+", "-"):
            continue
        text = line[1:].strip()
        if text and not text.startswith(comments):
            counts[path] = counts.get(path, 0) + 1
    return counts


def measure(s0_dir: Path, s1_dir: Path, patch: str, target: Target) -> dict:
    """Breadth and depth of the change from S₀ to S₁: files, lines, the units in each layer, the depth."""
    lines = code_lines(patch, target)
    by_layer: dict[str, list[str]] = {layer: [] for layer in LAYERS}
    for path, symbol in changed_units(s0_dir, s1_dir, sorted(lines)):  # every file with a changed line of code
        by_layer[layer_of(path, symbol, target)].append(f"{path}::{symbol}" if symbol else path)
    # Files the target excludes from breadth (e.g. translations) still count for depth.
    counted = {f: n for f, n in lines.items() if not any(fnmatch(f, g) for g in target.scope.breadth_exclude)}
    return {"files": sum(n >= MIN_FILE_LINES for n in counted.values()), "files_touched": len(lines),
            "lines": sum(counted.values()), "lines_excluded": sum(lines.values()) - sum(counted.values()),
            "lines_by_file": lines,
            "layers": by_layer, "depth": depth_reached({layer for layer, units in by_layer.items() if units})}


def shortfall(measured: dict, min_files: int, min_lines: int, depth: int) -> list[str]:
    """What the change lacks against the required breadth and depth; empty when it is enough."""
    missing = []
    if measured["files"] < min_files:
        missing.append(f"it changes {measured['files']} source file(s) with at least {MIN_FILE_LINES} lines of code "
                       f"each; at least {min_files} are required")
    if measured["lines"] < min_lines:
        missing.append(f"it changes {measured['lines']} line(s) of code; at least {min_lines} are required")
    if measured["depth"] < depth:
        reached = [layer for layer in LAYERS if measured["layers"][layer]] or ["none"]
        missing.append(f"it must {DEPTH_RULES[depth]}; it changes code in: {', '.join(reached)}")
    return missing


def describe(measured: dict) -> str:
    """One line for logs and memory."""
    layers = ", ".join(f"{layer} {len(units)}" for layer, units in measured["layers"].items() if units)
    return f"{measured['files']} files, {measured['lines']} lines, depth {measured['depth']} ({layers or 'no code'})"


def report(measured: dict, min_files: int, min_lines: int, depth: int) -> str:
    """The measurement against the requirement, for the explorer."""
    excluded = (f", not counting {measured['lines_excluded']} lines in files the target leaves out of breadth"
                if measured.get("lines_excluded") else "")
    lines = [(f"Measured: {measured['files']} source files with at least {MIN_FILE_LINES} changed lines of code "
              f"each ({measured.get('files_touched', measured['files'])} touched), {measured['lines']} lines of code "
              f"changed{excluded} "
              f"(required: at least {min_files} files and {min_lines} lines); depth {measured['depth']} "
              f"(required: {depth}).")]
    for layer in LAYERS:
        units = measured["layers"][layer]
        lines.append(f"- {layer}: {', '.join(units[:12]) + (' …' if len(units) > 12 else '') if units else '(none)'}")
    missing = shortfall(measured, min_files, min_lines, depth)
    lines.append("Still missing: " + "; ".join(missing) if missing else "The change meets the required size and depth.")
    return "\n".join(lines)


def layers_text(target: Target) -> str:
    """The target's layers with their hints, for the explorer."""
    lines = []
    for layer in LAYERS:
        spec = getattr(target.scope, layer)
        if not spec.paths and not spec.hint:
            continue
        paths = ", ".join(f"`{p}`" for p in spec.paths) or "(everything no other layer lists)"
        lines.append(f"- {layer}: {spec.hint + ' ' if spec.hint else ''}Paths: {paths}")
    return "\n".join(lines)


def agent_timeout(lines: int) -> float:
    """Seconds a solver gets for a task whose solution changes `lines` lines of code."""
    return 1800.0 if lines < 100 else 3600.0 if lines < 250 else 5400.0

