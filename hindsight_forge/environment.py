"""Docker environment of the target: the base image is state S₀ (step 2)."""

import subprocess
from pathlib import Path
from string import Template

from hindsight_forge.states import Target
from hindsight_forge.utils import run

DOCKERFILE_TEMPLATE = Template((Path(__file__).parent / "templates" / "Dockerfile").read_text())


def render_dockerfile(target: Target, base_commit: str) -> str:
    return DOCKERFILE_TEMPLATE.substitute(
        base_image=target.environment.base_image,
        system_packages=" ".join(target.environment.system_packages),
        repo_url=target.repo_url,
        base_commit=base_commit,
        install=target.environment.install,
        env="".join(f" {key}={value}" for key, value in target.environment.env.items()),
    )


def image_tag(target: Target, base_commit: str) -> str:
    return f"hindsight-forge/{target.name}:{base_commit[:12]}"


def build_image(context_dir: Path, tag: str) -> None:
    run(["docker", "build", "--quiet", "-t", tag, str(context_dir)], timeout=1800)


def run_in_image(
    tag: str, command: str, network: bool = False, timeout: int = 1200
) -> subprocess.CompletedProcess:
    """Run `command` in a throwaway container of `tag`, without network unless asked."""
    cmd = ["docker", "run", "--rm"]
    if not network:
        cmd += ["--network", "none"]
    return run(cmd + [tag, "sh", "-c", command], timeout=timeout, check=False)
