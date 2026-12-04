"""Application service orchestrating print-readiness checks and previews."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from scripts.print_check.domain import PrintReadinessReport, PrintTarget
from scripts.print_check.forma import FormaRunner, FormaToolchain
from scripts.print_check.profile import load_print_target

MISSING_TOOLCHAIN_WARNING = "Forma not installed — run `just forma-install`"


class PrintCheckService:
    """Assess an STL file for print readiness and render studio/heatmap previews."""

    def __init__(
        self,
        runner: FormaRunner,
        target_loader: Callable[[Optional[str]], PrintTarget],
    ) -> None:
        self.runner = runner
        self.target_loader = target_loader

    def assess(
        self,
        stl_path: Path,
        render: bool = True,
        material_override: Optional[str] = None,
    ) -> PrintReadinessReport:
        """Run print-readiness checks (and optional studio render) for `stl_path`."""
        target = self.target_loader(material_override)
        if not self.runner.toolchain.available:
            return PrintReadinessReport(
                printable=None,
                printer_id=target.printer_id,
                material_id=target.material_id,
                checks={},
                issues=[],
                stats={},
                preview_png=None,
                heatmap_png=None,
                warnings=[*target.warnings, MISSING_TOOLCHAIN_WARNING],
            )

        preview_path = stl_path.with_name(f"{stl_path.stem}.preview.png") if render else None
        heatmap_path = stl_path.with_name(f"{stl_path.stem}.heatmap.png")

        data = self.runner.check(stl_path, target, heatmap_png=heatmap_path)
        if preview_path is not None:
            self.runner.render(stl_path, preview_path)

        warnings = list(target.warnings)
        used_printer = data.get("printer_id")
        if target.printer_id is None and used_printer:
            warnings.append(f"Your printer isn't in Forma's list; build-volume check used {used_printer}")

        return PrintReadinessReport.from_forma_json(
            data,
            preview_png=str(preview_path) if preview_path is not None else None,
            heatmap_png=str(heatmap_path),
            warnings=warnings,
        )


def default_service(
    repo_root: Path,
    profile_path: Optional[Path] = None,
) -> PrintCheckService:
    """Build a PrintCheckService wired to the local repo toolchain and profile."""
    md_path = profile_path if profile_path is not None else repo_root / "data" / "printer-profile.md"
    toolchain = FormaToolchain.locate(repo_root=repo_root)
    return PrintCheckService(
        runner=FormaRunner(toolchain),
        target_loader=lambda material_override=None: load_print_target(md_path, material_override),
    )
