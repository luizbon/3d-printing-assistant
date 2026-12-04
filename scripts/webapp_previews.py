"""Attach Forma preview PNGs and print-readiness checks to webapp results."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts import webapp_paths


def _to_repo_rel(repo_root: Path, path_str: str) -> str:
    try:
        return Path(path_str).resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return path_str


def _append_unique(files: list[str], seen: set[str], repo_root: Path, path_str: str | None) -> None:
    if not path_str:
        return
    rel = _to_repo_rel(repo_root, path_str)
    if rel not in seen:
        seen.add(rel)
        files.append(rel)


def augment(
    repo_root: Path,
    files: list[str],
    service: Any,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Assess each STL in `files`, appending preview/heatmap PNGs and check summaries."""
    out_files = list(files)
    seen = set(out_files)
    checks: list[dict[str, Any]] = []

    for rel in files:
        if not rel.lower().endswith(".stl"):
            continue
        stl_path = webapp_paths.resolve_repo_path(repo_root, rel)
        if stl_path is None:
            checks.append({
                "file": rel,
                "printable": None,
                "summary": [],
                "warnings": [f"Skipped invalid path: {rel}"],
            })
            continue
        try:
            report = service.assess(stl_path)
            _append_unique(out_files, seen, repo_root, report.preview_png)
            _append_unique(out_files, seen, repo_root, report.heatmap_png)
            checks.append({
                "file": rel,
                "printable": report.printable,
                "summary": report.summary_lines(),
                "warnings": list(report.warnings),
            })
        except Exception as exc:
            checks.append({
                "file": rel,
                "printable": None,
                "summary": [],
                "warnings": [str(exc)],
            })

    return out_files, checks
