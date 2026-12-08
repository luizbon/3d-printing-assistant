"""Domain models for print-readiness reports and printer targets."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

CHECK_LABELS: dict[str, str] = {
    "wall_thickness": "walls too thin",
    "bed_adhesion": "may not stick to the bed",
    "build_volume": "too big for your printer",
    "overhangs": "steep overhangs",
    "bridges": "long bridges",
    "floating_islands": "floating parts",
    "watertight": "mesh has gaps",
    "clearance": "parts too close or overlapping",
    "material_and_swaps": "material or multi-colour issue",
}

STAT_KEYS = (
    "volume_mm3",
    "volume_cm3",
    "surface_area_mm2",
    "size_mm",
    "bed_contact_area_mm2",
    "overhang_face_count",
    "overhang_area_mm2",
    "bridge_face_count",
    "unsupported_ceiling_count",
    "thin_wall_face_count",
    "min_wall_measured_mm",
    "floating_island_count",
    "part_mass_g",
    "total_mass_g",
    "print_time_min",
    "total_time_min",
)


def _plain_check(check_name: str) -> str:
    return CHECK_LABELS.get(check_name, check_name.replace("_", " "))


@dataclass(frozen=True)
class PrintTarget:
    """Resolved target printer, material, and nozzle configuration."""

    printer_id: Optional[str]
    material_id: str
    nozzle_mm: float
    printer_name: str
    nozzle_type: str = "brass"
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CheckIssue:
    """Single print-readiness finding returned by Forma."""

    check: str
    severity: str
    message: str
    count: int = 1
    measured_value: Optional[float] = None
    threshold_value: Optional[float] = None
    location_mm: Optional[tuple[float, float, float]] = None

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> CheckIssue:
        """Build a CheckIssue from Forma JSON, dropping affected_faces."""
        loc = raw.get("location_mm")
        loc_tuple = (float(loc[0]), float(loc[1]), float(loc[2])) if isinstance(loc, list) and len(loc) == 3 else None
        return cls(
            check=str(raw.get("check") or ""),
            severity=str(raw.get("severity") or "Warning"),
            message=str(raw.get("message") or ""),
            count=int(raw["count"]) if raw.get("count") is not None else 1,
            measured_value=float(raw["measured_value"]) if raw.get("measured_value") is not None else None,
            threshold_value=float(raw["threshold_value"]) if raw.get("threshold_value") is not None else None,
            location_mm=loc_tuple,
        )


def _format_issue_line(prefix: str, issue: CheckIssue) -> str:
    return f"{prefix}: {_plain_check(issue.check)} — {issue.message}"


@dataclass(frozen=True)
class PrintReadinessReport:
    """Aggregated preview paths, DFM check results, stats, and plain-language summary."""

    printable: Optional[bool]
    printer_id: Optional[str]
    material_id: str
    checks: dict[str, str]
    issues: list[CheckIssue]
    stats: dict[str, Any]
    preview_png: Optional[str]
    heatmap_png: Optional[str]
    warnings: list[str]

    @classmethod
    def from_forma_json(
        cls,
        data: dict[str, Any],
        preview_png: Optional[str] = None,
        heatmap_png: Optional[str] = None,
        warnings: Optional[list[str]] = None,
    ) -> PrintReadinessReport:
        """Construct a report from `forma-print check --json` output, dropping face_severities."""
        raw_stats = data.get("stats") or {}
        subset_stats = {k: raw_stats[k] for k in STAT_KEYS if k in raw_stats}
        issues = [CheckIssue.from_dict(item) for item in (data.get("issues") or [])]
        return cls(
            printable=bool(data["printable"]) if data.get("printable") is not None else None,
            printer_id=data.get("printer_id"),
            material_id=str(data.get("material_id") or "PLA"),
            checks=dict(data.get("checks") or {}),
            issues=issues,
            stats=subset_stats,
            preview_png=preview_png,
            heatmap_png=heatmap_png,
            warnings=list(warnings or []),
        )

    def _estimate_line(self) -> Optional[str]:
        mass = self.stats.get("total_mass_g", self.stats.get("part_mass_g"))
        mins = self.stats.get("total_time_min", self.stats.get("print_time_min"))
        if mass is None or mins is None:
            return None
        return f"About {float(mass):.1f} g of {self.material_id}, roughly {float(mins):.0f} min"

    def summary_lines(self) -> list[str]:
        """Return plain-language Australian English lines describing print readiness."""
        lines: list[str] = []
        if self.printable is True:
            lines.append("Ready to print")
        elif self.printable is False:
            criticals = [i for i in self.issues if i.severity.lower() == "critical"]
            lines.extend(_format_issue_line("Fails", issue) for issue in criticals)
            if not criticals:
                lines.append("Not printable")
        else:
            lines.append("Print check unavailable")

        non_criticals = [i for i in self.issues if i.severity.lower() != "critical"]
        lines.extend(_format_issue_line("Worth a look", issue) for issue in non_criticals)

        estimate = self._estimate_line()
        if estimate is not None:
            lines.append(estimate)
        return lines
