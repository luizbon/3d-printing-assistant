"""Tests for scripts/forma_upstream.py."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from scripts import forma_upstream


def _git(cwd: Path | None, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd is not None else None,
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip()


def _commit_file(repo: Path, filename: str, content: str, message: str) -> None:
    (repo / filename).write_text(content)
    _git(repo, "add", filename)
    _git(repo, "commit", "-m", message)


def _setup_remotes(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create bare upstream, bare origin, and a working upstream writer repo."""
    upstream_bare = tmp_path / "upstream.git"
    origin_bare = tmp_path / "origin.git"
    _git(None, "init", "--bare", "-b", "main", str(upstream_bare))

    writer = tmp_path / "writer"
    _git(None, "clone", str(upstream_bare), str(writer))
    _git(writer, "config", "user.name", "Test")
    _git(writer, "config", "user.email", "test@example.com")
    _commit_file(writer, "README.md", "initial\n", "init upstream")
    _git(writer, "push", "origin", "main")

    _git(None, "clone", "--bare", str(upstream_bare), str(origin_bare))
    return upstream_bare, origin_bare, writer


def test_fetch_upstream_clones_missing_checkout_and_reports_incoming(tmp_path):
    upstream_bare, origin_bare, writer = _setup_remotes(tmp_path)
    _commit_file(writer, "CHANGELOG.md", "v2\n", "feat: upstream change")
    _git(writer, "push", "origin", "main")

    local_fork = tmp_path / "forma-local"
    cfg = forma_upstream.FormaRepoConfig(
        src=local_fork,
        origin_url=str(origin_bare),
        upstream_url=str(upstream_bare),
    )

    status = forma_upstream.fetch_upstream(cfg, sync_main=False)
    assert local_fork.exists()
    assert status.upstream_ref == "upstream/main"
    assert status.main_ahead == 0
    assert status.main_behind == 1
    assert status.assistant_behind is None
    assert status.main_synced is False
    assert len(status.new_commits) == 1
    assert "feat: upstream change" in status.new_commits[0]

    rendered = forma_upstream.format_status(status, cfg)
    assert "Incoming upstream commits:" in rendered
    assert "just forma-fetch --sync-main" in rendered


def test_fetch_upstream_updates_stale_url_and_syncs_main_from_assistant(tmp_path):
    upstream_bare, origin_bare, writer = _setup_remotes(tmp_path)
    local_fork = tmp_path / "forma-local"
    _git(None, "clone", str(origin_bare), str(local_fork))
    _git(local_fork, "config", "user.name", "Test")
    _git(local_fork, "config", "user.email", "test@example.com")
    _git(local_fork, "remote", "add", "upstream", str(tmp_path / "wrong-url.git"))
    _git(local_fork, "checkout", "-b", "assistant")
    _commit_file(local_fork, "FORK.md", "fork patch\n", "fork: local patch")

    _commit_file(writer, "UPSTREAM.md", "new\n", "upstream: second commit")
    _git(writer, "push", "origin", "main")

    cfg = forma_upstream.FormaRepoConfig(
        src=local_fork,
        origin_url=str(origin_bare),
        upstream_url=str(upstream_bare),
    )

    status = forma_upstream.fetch_upstream(cfg, sync_main=True)
    assert _git(local_fork, "remote", "get-url", "upstream") == str(upstream_bare)
    assert status.main_synced is True
    assert status.main_behind == 0
    assert status.assistant_behind == 1
    assert status.new_commits == ()

    rendered = forma_upstream.format_status(status, cfg)
    assert "(fast-forwarded)" in rendered
    assert "Local main is up to date with upstream." in rendered
    assert "To integrate: merge/rebase assistant" in rendered


def test_sync_main_when_on_main_and_error_paths(tmp_path):
    upstream_bare, origin_bare, writer = _setup_remotes(tmp_path)
    local_fork = tmp_path / "forma-local"
    _git(None, "clone", str(origin_bare), str(local_fork))
    _git(local_fork, "config", "user.name", "Test")
    _git(local_fork, "config", "user.email", "test@example.com")

    _commit_file(writer, "UPSTREAM.md", "u1\n", "upstream: u1")
    _git(writer, "push", "origin", "main")

    cfg = forma_upstream.FormaRepoConfig(
        src=local_fork,
        origin_url=str(origin_bare),
        upstream_url=str(upstream_bare),
    )

    # Dirty working tree blocks sync_main
    (local_fork / "dirty.txt").write_text("uncommitted")
    with pytest.raises(forma_upstream.FormaUpstreamError, match="uncommitted changes"):
        forma_upstream.fetch_upstream(cfg, sync_main=True)
    (local_fork / "dirty.txt").unlink()

    # Clean working tree on main fast-forwards cleanly
    status = forma_upstream.fetch_upstream(cfg, sync_main=True)
    assert status.main_synced is True
    assert status.main_behind == 0

    # Diverged local main refuses ff-only sync
    _commit_file(local_fork, "LOCAL.md", "local\n", "local diverge")
    _commit_file(writer, "UPSTREAM2.md", "u2\n", "upstream: u2")
    _git(writer, "push", "origin", "main")
    with pytest.raises(forma_upstream.FormaUpstreamError, match="ff-only"):
        forma_upstream.fetch_upstream(cfg, sync_main=True)

    # Missing upstream branch raises error
    bad_branch_cfg = forma_upstream.FormaRepoConfig(
        src=local_fork,
        origin_url=str(origin_bare),
        upstream_url=str(upstream_bare),
        upstream_branch="nonexistent",
    )
    with pytest.raises(forma_upstream.FormaUpstreamError, match="not found after fetch"):
        forma_upstream.fetch_upstream(bad_branch_cfg)

    # Non-git directory raises error
    non_git = tmp_path / "not-a-repo"
    non_git.mkdir()
    non_git_cfg = forma_upstream.FormaRepoConfig(
        src=non_git,
        origin_url=str(origin_bare),
        upstream_url=str(upstream_bare),
    )
    with pytest.raises(forma_upstream.FormaUpstreamError, match="not a git repository"):
        forma_upstream.fetch_upstream(non_git_cfg)


def test_cli_main_exit_codes(tmp_path, capsys):
    upstream_bare, origin_bare, _writer = _setup_remotes(tmp_path)
    local_fork = tmp_path / "cli-fork"

    rc_ok = forma_upstream.main([
        "--src", str(local_fork),
        "--origin", str(origin_bare),
        "--upstream", str(upstream_bare),
    ])
    assert rc_ok == 0
    assert "Upstream:" in capsys.readouterr().out

    non_git = tmp_path / "plain-dir"
    non_git.mkdir()
    rc_err = forma_upstream.main([
        "--src", str(non_git),
        "--origin", str(origin_bare),
        "--upstream", str(upstream_bare),
    ])
    assert rc_err == 1
    assert "error:" in capsys.readouterr().err
