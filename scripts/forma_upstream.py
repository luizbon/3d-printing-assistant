#!/usr/bin/env python3
"""Fetch upstream wrong-nebula/forma into the local Forma fork checkout.

Ensures the local fork checkout exists, configures its `upstream` remote,
fetches upstream and origin refs, reports incoming commits against local `main`
and `assistant`, and optionally fast-forwards local `main`.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence


class FormaUpstreamError(RuntimeError):
    """Raised when fetching or syncing the local Forma checkout fails."""


@dataclass(frozen=True)
class FormaRepoConfig:
    """Repository paths and remote URLs for the local Forma fork."""

    src: Path
    origin_url: str
    upstream_url: str
    upstream_branch: str = "main"


@dataclass(frozen=True)
class UpstreamStatus:
    """Summary of upstream state compared to local fork branches."""

    upstream_ref: str
    upstream_sha: str
    main_ahead: int
    main_behind: int
    assistant_behind: Optional[int]
    new_commits: tuple[str, ...]
    main_synced: bool


def _run_git(cwd: Optional[Path], args: Sequence[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd is not None else None,
        capture_output=True,
        text=True,
    )
    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip() or f"exit code {proc.returncode}"
        raise FormaUpstreamError(f"git {' '.join(args)} failed: {detail}")
    return proc


def _ensure_checkout(config: FormaRepoConfig) -> None:
    if not config.src.exists():
        config.src.parent.mkdir(parents=True, exist_ok=True)
        _run_git(None, ["clone", config.origin_url, str(config.src)])
        return

    probe = _run_git(config.src, ["rev-parse", "--git-dir"], check=False)
    if probe.returncode != 0:
        raise FormaUpstreamError(f"{config.src} exists but is not a git repository.")


def _ensure_upstream_remote(src: Path, upstream_url: str) -> None:
    current = _run_git(src, ["remote", "get-url", "upstream"], check=False)
    if current.returncode != 0:
        _run_git(src, ["remote", "add", "upstream", upstream_url])
    elif current.stdout.strip() != upstream_url:
        _run_git(src, ["remote", "set-url", "upstream", upstream_url])


def _fetch_remotes(src: Path) -> None:
    _run_git(src, ["fetch", "upstream", "--prune", "--tags"])
    has_origin = _run_git(src, ["remote", "get-url", "origin"], check=False)
    if has_origin.returncode == 0:
        _run_git(src, ["fetch", "origin", "--prune"])


def _ref_exists(src: Path, ref_name: str) -> bool:
    return _run_git(src, ["rev-parse", "--verify", "--quiet", ref_name], check=False).returncode == 0


def _ahead_behind(src: Path, local_ref: str, upstream_ref: str) -> tuple[int, int]:
    out = _run_git(src, ["rev-list", "--left-right", "--count", f"{local_ref}...{upstream_ref}"]).stdout.strip()
    ahead_str, behind_str = out.split()
    return int(ahead_str), int(behind_str)


def _incoming_commits(src: Path, base_ref: str, upstream_ref: str, limit: int = 20) -> tuple[str, ...]:
    out = _run_git(src, ["log", "--oneline", f"-n{limit}", f"{base_ref}..{upstream_ref}"]).stdout.strip()
    if not out:
        return ()
    return tuple(out.splitlines())


def _sync_local_main(src: Path, upstream_ref: str, branch: str) -> None:
    dirty = _run_git(src, ["status", "--porcelain"]).stdout.strip()
    if dirty:
        raise FormaUpstreamError(f"Cannot sync {branch}: working tree in {src} has uncommitted changes.")

    head_branch = _run_git(src, ["branch", "--show-current"]).stdout.strip()
    if head_branch == branch:
        _run_git(src, ["merge", "--ff-only", upstream_ref])
    else:
        _run_git(src, ["fetch", "upstream", f"{branch}:{branch}"])


def fetch_upstream(config: FormaRepoConfig, *, sync_main: bool = False) -> UpstreamStatus:
    """Fetch upstream Forma into config.src and optionally fast-forward local main."""
    _ensure_checkout(config)
    _ensure_upstream_remote(config.src, config.upstream_url)
    _fetch_remotes(config.src)

    upstream_ref = f"upstream/{config.upstream_branch}"
    if not _ref_exists(config.src, upstream_ref):
        raise FormaUpstreamError(f"Upstream branch {upstream_ref} not found after fetch.")

    main_synced = False
    if sync_main and _ref_exists(config.src, f"refs/heads/{config.upstream_branch}"):
        _sync_local_main(config.src, upstream_ref, config.upstream_branch)
        main_synced = True

    upstream_sha = _run_git(config.src, ["rev-parse", "--short", upstream_ref]).stdout.strip()
    has_local_main = _ref_exists(config.src, f"refs/heads/{config.upstream_branch}")
    main_ahead, main_behind = (
        _ahead_behind(config.src, config.upstream_branch, upstream_ref) if has_local_main else (0, 0)
    )
    assistant_behind = (
        _ahead_behind(config.src, "assistant", upstream_ref)[1]
        if _ref_exists(config.src, "refs/heads/assistant")
        else None
    )
    base_ref = config.upstream_branch if has_local_main else "HEAD"
    new_commits = _incoming_commits(config.src, base_ref, upstream_ref)

    return UpstreamStatus(
        upstream_ref=upstream_ref,
        upstream_sha=upstream_sha,
        main_ahead=main_ahead,
        main_behind=main_behind,
        assistant_behind=assistant_behind,
        new_commits=new_commits,
        main_synced=main_synced,
    )


def format_status(status: UpstreamStatus, config: FormaRepoConfig) -> str:
    """Render a plain-language summary of upstream fetch results."""
    lines = [
        f"Forma checkout: {config.src}",
        f"Upstream:       {status.upstream_ref} @ {status.upstream_sha} ({config.upstream_url})",
        f"Local {config.upstream_branch}:     ahead {status.main_ahead}, behind {status.main_behind}"
        + (" (fast-forwarded)" if status.main_synced else ""),
    ]
    if status.assistant_behind is not None:
        lines.append(f"Local assistant: behind {status.upstream_ref} by {status.assistant_behind} commit(s)")

    if status.new_commits:
        lines.append("Incoming upstream commits:")
        lines.extend(f"  {entry}" for entry in status.new_commits)
        if not status.main_synced:
            lines.append("Next: run `just forma-fetch --sync-main` to fast-forward local main.")
    else:
        lines.append("Local main is up to date with upstream.")

    if status.assistant_behind:
        lines.append(
            "To integrate: merge/rebase assistant, run `just forma-test` and `just forma-dev`, "
            "then update `forma_rev` and run `just forma-install`."
        )
    return "\n".join(lines)


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Fetch upstream wrong-nebula/forma into the local fork checkout")
    ap.add_argument("--src", type=Path, required=True, help="Path to local Forma checkout")
    ap.add_argument("--origin", type=str, required=True, help="Fork origin repository URL")
    ap.add_argument("--upstream", type=str, required=True, help="Upstream Forma repository URL")
    ap.add_argument("--branch", type=str, default="main", help="Upstream branch to track (default: main)")
    ap.add_argument("--sync-main", action="store_true", help="Fast-forward local main to upstream/<branch>")
    return ap.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    config = FormaRepoConfig(
        src=args.src,
        origin_url=args.origin,
        upstream_url=args.upstream,
        upstream_branch=args.branch,
    )
    try:
        status = fetch_upstream(config, sync_main=args.sync_main)
    except FormaUpstreamError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(format_status(status, config))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
