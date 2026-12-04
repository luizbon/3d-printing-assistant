#!/usr/bin/env python3
"""Compute Change Risk Anti-Patterns (CRAP) scores from radon CC and coverage JSON."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

THRESHOLD = 30.0


def crap_score(comp: float, cov: float) -> float:
    """Return CRAP(m) = comp^2 * (1 - cov)^3 + comp."""
    return (comp ** 2) * ((1.0 - cov) ** 3) + comp


def function_coverage(
    lineno: int,
    endline: int,
    executed: set[int],
    missing: set[int],
) -> float:
    """Compute statement coverage inside [lineno, endline]; 0 measurable lines -> 1.0."""
    exec_count = sum(1 for ln in executed if lineno <= ln <= endline)
    miss_count = sum(1 for ln in missing if lineno <= ln <= endline)
    total = exec_count + miss_count
    if total == 0:
        return 1.0
    return exec_count / total


def _lookup_file_cov(path_key: str, cov_files: dict[str, Any]) -> tuple[set[int], set[int]]:
    norm = Path(path_key).as_posix()
    entry = cov_files.get(norm)
    if entry is None:
        for k, val in cov_files.items():
            if Path(k).as_posix().endswith(norm):
                entry = val
                break
    if not entry:
        return set(), set()
    return set(entry.get("executed_lines", [])), set(entry.get("missing_lines", []))


def extract_blocks(radon_data: dict[str, Any], coverage_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Combine radon CC output and coverage.py JSON into per-function CRAP records."""
    cov_files = coverage_data.get("files", {})
    records: list[dict[str, Any]] = []
    for file_path, blocks in radon_data.items():
        if not isinstance(blocks, list):
            continue
        executed, missing = _lookup_file_cov(file_path, cov_files)
        for block in blocks:
            if block.get("type") not in ("function", "method"):
                continue
            lineno = int(block["lineno"])
            endline = int(block["endline"])
            comp = float(block["complexity"])
            cov = function_coverage(lineno, endline, executed, missing)
            classname = block.get("classname")
            qualname = f"{classname}.{block['name']}" if classname else block["name"]
            records.append(
                {
                    "file": Path(file_path).as_posix(),
                    "name": qualname,
                    "lineno": lineno,
                    "endline": endline,
                    "complexity": int(comp),
                    "coverage": cov,
                    "crap": crap_score(comp, cov),
                }
            )
    records.sort(key=lambda r: r["crap"], reverse=True)
    return records


def find_offenders(records: list[dict[str, Any]], threshold: float = THRESHOLD) -> list[dict[str, Any]]:
    """Return records exceeding threshold, sorted worst-first."""
    return sorted((r for r in records if r["crap"] > threshold), key=lambda r: r["crap"], reverse=True)


def _format_row(r: dict[str, Any]) -> str:
    return (
        f"{r['crap']:7.2f}  cc={r['complexity']:2d}  cov={r['coverage']*100:5.1f}%  "
        f"{r['file']}:{r['lineno']} {r['name']}"
    )


def _radon_executable() -> str:
    radon_bin = Path(sys.executable).parent / "radon"
    if radon_bin.exists():
        return str(radon_bin)
    return shutil.which("radon") or "radon"


def run_radon(target: str = "scripts", runner: Callable[..., Any] = subprocess.run) -> dict[str, Any]:
    """Execute `radon cc -j` and parse the JSON payload."""
    proc = runner([_radon_executable(), "cc", "-j", target], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"radon failed: {proc.stderr}")
    return json.loads(proc.stdout or "{}")


def load_coverage(cov_path: Path) -> dict[str, Any]:
    """Load coverage.py JSON data from disk."""
    if not cov_path.exists():
        raise FileNotFoundError(f"Coverage JSON not found: {cov_path}")
    return json.loads(cov_path.read_text())


def report(records: list[dict[str, Any]], threshold: float = THRESHOLD, out: Any = None, err: Any = None) -> int:
    """Print the worst 15 CRAP scores and return 1 if any exceed threshold."""
    out = out or sys.stdout
    err = err or sys.stderr
    print("Worst 15 CRAP scores:", file=out)
    for r in records[:15]:
        print(" ", _format_row(r), file=out)

    offenders = find_offenders(records, threshold)
    if offenders:
        print(f"\nFAILED: {len(offenders)} function(s) exceed CRAP > {threshold:.0f}:", file=err)
        for r in offenders:
            print(" ", _format_row(r), file=err)
        return 1
    print(f"\nOK: all {len(records)} function(s) have CRAP <= {threshold:.0f}.", file=out)
    return 0


def main(argv: list[str] | None = None, runner: Callable[..., Any] = subprocess.run) -> int:
    args = argv if argv is not None else sys.argv[1:]
    cov_path = Path(args[0]) if args else Path("coverage.json")
    try:
        cov_data = load_coverage(cov_path)
        radon_data = run_radon("scripts", runner=runner)
    except (FileNotFoundError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    records = extract_blocks(radon_data, cov_data)
    return report(records)


if __name__ == "__main__":
    raise SystemExit(main())
