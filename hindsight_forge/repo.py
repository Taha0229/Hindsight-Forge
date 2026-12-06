"""Git operations on the target repository (step 1)."""

import re
from pathlib import Path

from hindsight_forge.utils import run

# Release tags such as 8.5.1 or v3.24.0; pre-releases (8.5.0rc1) don't match.
RELEASE_TAG = re.compile(r"^v?(\d+(?:\.\d+)+)$")
FULL_HASH = re.compile(r"^[0-9a-f]{40}$")


def sync_bare_clone(repo_url: str, path: Path) -> Path:
    """Clone `repo_url` bare into `path`, or fetch its branches and tags if already there."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "--quiet", "--bare", repo_url, str(path)], timeout=900)
    run(
        ["git", "fetch", "--quiet", "--force", "--prune", "origin",
         "+refs/heads/*:refs/heads/*", "+refs/tags/*:refs/tags/*"],
        cwd=path,
        timeout=900,
    )
    return path


def release_tags(repo: Path) -> list[str]:
    """Release tags, newest first."""
    tags = run(["git", "tag", "--list"], cwd=repo).stdout.split()
    releases = [t for t in tags if RELEASE_TAG.match(t)]
    version = lambda t: tuple(int(p) for p in RELEASE_TAG.match(t).group(1).split("."))
    return sorted(releases, key=version, reverse=True)


def resolve_release(repo: Path, ref: str) -> tuple[str, str]:
    """(tag, full commit hash) for a release tag, or for the newest one when `ref` is "latest"."""
    releases = release_tags(repo)
    if not releases:
        raise ValueError(f"{repo} has no release tags")
    tag = releases[0] if ref == "latest" else ref
    if tag not in releases:
        raise ValueError(f"{ref!r} is not a release tag of {repo}; newest is {releases[0]}")

    commit = run(["git", "rev-parse", f"{tag}^{{commit}}"], cwd=repo).stdout.strip()
    if not FULL_HASH.match(commit):
        raise ValueError(f"{tag} resolved to {commit!r}, not a 40-character hash")
    return tag, commit


def resolve_ref(repo: Path, ref: str) -> tuple[str, str]:
    """(ref, full commit hash) for a 40-character commit, a release tag, or "latest"."""
    if FULL_HASH.match(ref):
        run(["git", "cat-file", "-e", f"{ref}^{{commit}}"], cwd=repo)  # raises if the commit is missing
        return ref[:12], ref
    return resolve_release(repo, ref)
