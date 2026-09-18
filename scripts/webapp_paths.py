"""Shared repo-root path containment helper.

Used by scripts/webapp.py's /api/files/ handler and by the API-backend tool
loop's read_file/write_file tools (scripts/webapp_api_backends.py) — both
need to accept a repo-relative path from an untrusted source (the browser,
or a model's tool call) and refuse anything that would escape the repo.
"""

from pathlib import Path
from typing import Optional


def resolve_repo_path(repo_root: Path, rel: str) -> Optional[Path]:
    """Resolve `rel` against `repo_root`, returning None if the result would
    escape the repo root (e.g. via `../` traversal or an absolute path)."""
    candidate = (repo_root / rel).resolve()
    root = repo_root.resolve()
    if not str(candidate).startswith(str(root)):
        return None
    return candidate
