"""CLI entry point: python -m scripts.print_check <stl>."""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path
from typing import Optional

from scripts.print_check.forma import FormaError
from scripts.print_check.profile import PrinterProfileError
from scripts.print_check.service import default_service

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def _parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        prog="python -m scripts.print_check",
        description="Render preview PNGs and run Forma print-readiness checks on an STL.",
    )
    ap.add_argument("stl", type=Path, help="Path to the STL file to check")
    ap.add_argument("--material", type=str, default=None, help="Override material (e.g. PLA, PETG, TPU)")
    ap.add_argument("--no-render", action="store_true", help="Skip 4-view studio preview PNG")
    ap.add_argument("--json", action="store_true", help="Print structured JSON output")
    ap.add_argument("--profile", type=Path, default=None, help="Path to printer-profile.md")
    return ap.parse_args(argv)


def _format_text(report_obj) -> str:
    lines = list(report_obj.summary_lines())
    for warning in report_obj.warnings:
        lines.append(f"Note: {warning}")
    if report_obj.preview_png:
        lines.append(f"Preview: {report_obj.preview_png}")
    if report_obj.heatmap_png:
        lines.append(f"Heatmap: {report_obj.heatmap_png}")
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    args = _parse_args(argv)
    if not args.stl.exists():
        print(f"STL file not found: {args.stl}", file=sys.stderr)
        return 1
    try:
        service = default_service(REPO_ROOT, profile_path=args.profile)
        report = service.assess(args.stl, render=not args.no_render, material_override=args.material)
    except (PrinterProfileError, FormaError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if args.json:
        payload = dataclasses.asdict(report)
        payload["summary"] = report.summary_lines()
        print(json.dumps(payload, indent=2))
    else:
        print(_format_text(report))

    if report.printable is True:
        return 0
    if report.printable is False:
        return 3
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
