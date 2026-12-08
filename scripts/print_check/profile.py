"""Parse data/printer-profile.md into a Forma PrintTarget."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from scripts.print_check.domain import PrintTarget

PRINTER_ALIASES: dict[str, str] = {
    "anycubic kobra s1": "anycubic_kobra_s1",
    "bambu lab a1 mini": "bambu_a1_mini",
    "bambu a1 mini": "bambu_a1_mini",
    "bambu lab a1": "bambu_a1",
    "bambu a1": "bambu_a1",
    "bambu lab p1s": "bambu_p1s",
    "bambu p1s": "bambu_p1s",
    "bambu lab x1 carbon": "bambu_x1c",
    "bambu lab x1c": "bambu_x1c",
    "bambu lab h2d": "bambu_h2d_single",
    "bambu lab h2d dual": "bambu_h2d_dual",
    "prusa mk4s": "prusa_mk4s",
    "prusa core one": "prusa_core_one",
    "prusa xl": "prusa_xl",
    "voron 2.4 250": "voron_24_250",
    "voron 2.4 300": "voron_24_300",
    "voron 2.4 350": "voron_24_350",
    "creality k1c": "creality_k1c",
    "creality k2 plus": "creality_k2_plus",
}

SUPPORTED_MATERIALS = {"PLA", "PETG", "ABS", "ASA", "TPU"}

_FIELD_RE = re.compile(r"^\s*[-*]\s*\*\*([^*]+)\*\*\s*:\s*(.*)$")


class PrinterProfileError(RuntimeError):
    """Raised when the printer profile file is missing or unreadable."""


def _parse_fields(md_text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in md_text.splitlines():
        match = _FIELD_RE.match(line)
        if match:
            fields[match.group(1).strip().lower()] = match.group(2).strip()
    return fields


def _map_printer(printer_name: str) -> Optional[str]:
    if not printer_name:
        return None
    cleaned = re.sub(r"\([^)]*\)", "", printer_name).strip().lower()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if cleaned in PRINTER_ALIASES:
        return PRINTER_ALIASES[cleaned]
    for alias, printer_id in PRINTER_ALIASES.items():
        if cleaned.startswith(alias):
            return printer_id
    return None


def _parse_nozzle(raw_nozzle: Optional[str]) -> float:
    if not raw_nozzle:
        return 0.4
    match = re.search(r"(\d+(?:\.\d+)?)", raw_nozzle)
    return float(match.group(1)) if match else 0.4


def normalize_nozzle_type(raw_nozzle_type: Optional[str]) -> str:
    """Normalise free-text nozzle material to a canonical identifier."""
    if not raw_nozzle_type:
        return "brass"
    cleaned = raw_nozzle_type.strip().lower()
    if "hardened" in cleaned or cleaned == "hs" or " hs" in cleaned:
        return "hardened_steel"
    if "stainless" in cleaned:
        return "stainless_steel"
    return "brass"


def _map_material(raw_material: str) -> tuple[str, list[str]]:
    trimmed = raw_material.strip()
    upper = trimmed.upper()
    if upper.startswith("TPU"):
        warnings = []
        if upper not in ("TPU", "TPU 95A"):
            warnings.append(f"Forma models TPU as 95A; your {trimmed} is stiffer")
        return "TPU", warnings
    for candidate in SUPPORTED_MATERIALS:
        if upper == candidate or upper.startswith(candidate + " "):
            return candidate, []
    return upper, []


def load_print_target(md_path: Path, material_override: Optional[str] = None) -> PrintTarget:
    """Load printer, nozzle, and material settings from data/printer-profile.md."""
    if not md_path.exists():
        raise PrinterProfileError(
            f"Printer profile not found at {md_path}. "
            "Please set up a printer profile in data/printer-profile.md (see data/README.md)."
        )

    fields = _parse_fields(md_path.read_text())
    printer_name = fields.get("printer") or ""
    printer_id = _map_printer(printer_name)
    raw_nozzle_size = fields.get("nozzle size")
    nozzle_mm = _parse_nozzle(raw_nozzle_size)
    raw_nozzle_type = fields.get("nozzle type") or raw_nozzle_size
    nozzle_type = normalize_nozzle_type(raw_nozzle_type)

    if material_override and material_override.strip():
        raw_material = material_override.strip()
    else:
        materials_csv = fields.get("materials on hand") or ""
        raw_material = materials_csv.split(",")[0].strip()

    if raw_material:
        material_id, warnings = _map_material(raw_material)
    else:
        material_id, warnings = "PLA", []
    return PrintTarget(
        printer_id=printer_id,
        material_id=material_id,
        nozzle_mm=nozzle_mm,
        printer_name=printer_name,
        nozzle_type=nozzle_type,
        warnings=warnings,
    )
