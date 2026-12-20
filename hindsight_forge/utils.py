import json
import shlex
import subprocess
from pathlib import Path
from typing import Any

from hindsight_forge.logging_utils import get_logger

logger = get_logger(__name__)


class CommandError(RuntimeError):
    def __init__(self, cmd: list[str], result: subprocess.CompletedProcess):
        self.result = result
        output = (result.stderr or result.stdout or "").strip()[-2000:]
        super().__init__(f"`{shlex.join(cmd)}` exited {result.returncode}:\n{output}")


# Arguments whose value is not logged: the Vertex proxy's key travels in Claude Code's custom headers.
_SECRET_ARGS = ("ANTHROPIC_CUSTOM_HEADERS=",)


def _redact(cmd: list[str]) -> list[str]:
    return [next((f"{p}<redacted>" for p in _SECRET_ARGS if arg.startswith(p)), arg) for arg in cmd]


def run(
    cmd: list[str],
    cwd: str | Path | None = None,
    timeout: int = 600,
    check: bool = True,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess:
    """Run a command, capturing text output. Raises `CommandError` on failure when `check`."""
    logger.info(f"$ {shlex.join(_redact(cmd))}")
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env)
    if check and result.returncode != 0:
        raise CommandError(cmd, result)
    return result


def update_manifest(run_dir: str | Path, **fields: Any) -> None:
    """Merge `fields` into the run's `run.json`, the record of what each step fixed."""
    path = Path(run_dir) / "run.json"
    manifest = json.loads(path.read_text()) if path.exists() else {}
    manifest.update(fields)
    path.write_text(json.dumps(manifest, indent=2) + "\n")
