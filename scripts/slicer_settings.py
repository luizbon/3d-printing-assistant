"""Slicer, printer, filament, and nozzle settings builder for 3MF projects.

Encapsulates domain value objects (`NozzleFilamentParams`, `MaterialProfile`,
`SlicerPrinterConfig`, `FilamentSlot`) and produces BambuStudio /
AnycubicSlicerNext-compatible `Metadata/project_settings.config` payloads with
settings for every filament slot and both nozzle options (Brass and Hardened
Steel).
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.print_check.profile import _parse_fields, _parse_nozzle, normalize_nozzle_type  # noqa: E402

REPO_ROOT = _REPO_ROOT
DEFAULT_PROFILE_PATH = REPO_ROOT / "data" / "printer-profile.md"
DEFAULT_PRESETS_ROOT = Path.home() / "Library" / "Application Support" / "AnycubicSlicerNext"
DEFAULT_PRINT_SETTINGS_ID = "0.20mm Standard @Anycubic Kobra S1 0.4 nozzle"

_BUILD_VOL_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)", re.I)

NOZZLE_SETTINGS_SUFFIX = {
    "hardened_steel": "Hardened steel",
    "stainless_steel": "Stainless steel",
}

DEFAULT_PROCESS_SETTINGS: dict[str, str] = {
    "layer_height": "0.2",
    "initial_layer_print_height": "0.2",
    "line_width": "0.42",
    "initial_layer_line_width": "0.5",
    "wall_loops": "2",
    "bottom_shell_layers": "3",
    "top_shell_layers": "5",
    "top_shell_thickness": "1",
    "sparse_infill_density": "15%",
    "sparse_infill_pattern": "gyroid",
    "top_surface_pattern": "monotonicline",
    "bottom_surface_pattern": "monotonic",
    "internal_solid_infill_pattern": "rectilinear",
    "detect_thin_wall": "0",
    "wall_generator": "classic",
    "only_one_wall_top": "1",
    "outer_wall_speed": "200",
    "inner_wall_speed": "300",
    "sparse_infill_speed": "270",
    "internal_solid_infill_speed": "250",
    "top_surface_speed": "200",
    "initial_layer_speed": "50",
    "initial_layer_infill_speed": "80",
    "bridge_speed": "50",
    "enable_support": "0",
    "support_type": "tree(auto)",
    "support_threshold_angle": "30",
    "elefant_foot_compensation": "0.1",
}


@dataclass(frozen=True)
class NozzleFilamentParams:
    """Nozzle-specific temperature, cooling, and volumetric flow settings."""

    nozzle_temp: int
    initial_layer_temp: int
    fan_min_speed: int
    fan_max_speed: int
    fan_cooling_layer_time: int
    slow_down_layer_time: int
    max_volumetric_speed: float


@dataclass(frozen=True)
class MaterialProfile:
    """Calibrated baseline parameters for one filament material across nozzles."""

    material: str
    filament_id: str
    density: float
    flow_ratio: float
    bed_temp: int
    bed_temp_initial: int
    overhang_fan_speed: int
    close_fan_first_layers: int
    exhaust_fan_speed: int
    additional_fan_speed: int
    pressure_advance: float
    enable_pressure_advance: bool
    retraction_length: float
    retraction_speed: int
    temp_range_low: int
    temp_range_high: int
    brass: NozzleFilamentParams
    hardened_steel: NozzleFilamentParams

    def params_for(self, nozzle_type: str) -> NozzleFilamentParams:
        """Return nozzle-specific parameters matching the active nozzle type."""
        return self.hardened_steel if nozzle_type == "hardened_steel" else self.brass


@dataclass(frozen=True)
class SlicerPrinterConfig:
    """Resolved printer, build-volume, nozzle, and slicer configuration."""

    printer_name: str
    printer_model: str
    printer_settings_id: str
    build_volume_mm: tuple[float, float, float]
    nozzle_mm: float
    nozzle_type: str
    slicer: str
    default_material: str


@dataclass(frozen=True)
class FilamentSlot:
    """Resolved single filament slot bound into a 3MF project."""

    material: str
    color_hex: str
    preset_name: str
    profile: MaterialProfile


MATERIAL_CATALOG: dict[str, MaterialProfile] = {
    "PLA": MaterialProfile(
        material="PLA",
        filament_id="GFPLA",
        density=1.24,
        flow_ratio=0.98,
        bed_temp=55,
        bed_temp_initial=55,
        overhang_fan_speed=100,
        close_fan_first_layers=1,
        exhaust_fan_speed=60,
        additional_fan_speed=60,
        pressure_advance=0.035,
        enable_pressure_advance=True,
        retraction_length=0.8,
        retraction_speed=40,
        temp_range_low=190,
        temp_range_high=240,
        brass=NozzleFilamentParams(210, 220, 100, 100, 100, 8, 16.0),
        hardened_steel=NozzleFilamentParams(220, 220, 100, 100, 100, 12, 15.0),
    ),
    "PETG": MaterialProfile(
        material="PETG",
        filament_id="GFPETG",
        density=1.27,
        flow_ratio=0.98,
        bed_temp=75,
        bed_temp_initial=75,
        overhang_fan_speed=70,
        close_fan_first_layers=3,
        exhaust_fan_speed=30,
        additional_fan_speed=0,
        pressure_advance=0.04,
        enable_pressure_advance=True,
        retraction_length=0.8,
        retraction_speed=30,
        temp_range_low=220,
        temp_range_high=260,
        brass=NozzleFilamentParams(230, 230, 30, 60, 30, 12, 12.0),
        hardened_steel=NozzleFilamentParams(245, 245, 20, 40, 30, 12, 9.0),
    ),
    "TPU": MaterialProfile(
        material="TPU",
        filament_id="GFTPU",
        density=1.24,
        flow_ratio=1.0,
        bed_temp=35,
        bed_temp_initial=35,
        overhang_fan_speed=100,
        close_fan_first_layers=1,
        exhaust_fan_speed=70,
        additional_fan_speed=60,
        pressure_advance=0.02,
        enable_pressure_advance=False,
        retraction_length=1.0,
        retraction_speed=30,
        temp_range_low=190,
        temp_range_high=240,
        brass=NozzleFilamentParams(210, 215, 100, 100, 100, 12, 3.2),
        hardened_steel=NozzleFilamentParams(220, 225, 100, 100, 100, 12, 3.0),
    ),
    "ABS": MaterialProfile(
        material="ABS",
        filament_id="GFABS",
        density=1.05,
        flow_ratio=0.96,
        bed_temp=100,
        bed_temp_initial=100,
        overhang_fan_speed=50,
        close_fan_first_layers=3,
        exhaust_fan_speed=0,
        additional_fan_speed=0,
        pressure_advance=0.03,
        enable_pressure_advance=True,
        retraction_length=0.8,
        retraction_speed=40,
        temp_range_low=230,
        temp_range_high=280,
        brass=NozzleFilamentParams(250, 255, 10, 30, 30, 10, 12.0),
        hardened_steel=NozzleFilamentParams(260, 265, 10, 30, 30, 10, 10.0),
    ),
    "ASA": MaterialProfile(
        material="ASA",
        filament_id="GFASA",
        density=1.07,
        flow_ratio=0.96,
        bed_temp=100,
        bed_temp_initial=100,
        overhang_fan_speed=50,
        close_fan_first_layers=3,
        exhaust_fan_speed=0,
        additional_fan_speed=0,
        pressure_advance=0.03,
        enable_pressure_advance=True,
        retraction_length=0.8,
        retraction_speed=40,
        temp_range_low=235,
        temp_range_high=280,
        brass=NozzleFilamentParams(255, 260, 10, 30, 30, 10, 12.0),
        hardened_steel=NozzleFilamentParams(265, 270, 10, 30, 30, 10, 10.0),
    ),
}


def _parse_build_volume(raw_volume: Optional[str]) -> tuple[float, float, float]:
    if not raw_volume:
        return (250.0, 250.0, 250.0)
    match = _BUILD_VOL_RE.search(raw_volume)
    if not match:
        return (250.0, 250.0, 250.0)
    return (float(match.group(1)), float(match.group(2)), float(match.group(3)))


def _canonical_material(raw_material: Optional[str]) -> str:
    upper = (raw_material or "PLA").strip().upper()
    if upper in MATERIAL_CATALOG:
        return upper
    for candidate in MATERIAL_CATALOG:
        if upper.startswith(candidate + " ") or upper.startswith(candidate + "-"):
            return candidate
    return "PLA"


def _clean_printer_model(printer_name: str) -> str:
    cleaned = re.sub(r"\([^)]*\)", "", printer_name).strip()
    return re.sub(r"\s+", " ", cleaned) or "Anycubic Kobra S1"


def _derive_printer_settings_id(printer_model: str, nozzle_mm: float, nozzle_type: str) -> str:
    base = f"{printer_model} {nozzle_mm:g} nozzle"
    suffix = NOZZLE_SETTINGS_SUFFIX.get(nozzle_type)
    return f"{base} - {suffix}" if suffix else base


def load_slicer_profile(
    profile_path: Optional[Path] = None,
    nozzle_type_override: Optional[str] = None,
) -> SlicerPrinterConfig:
    """Load printer and nozzle configuration from printer-profile.md with safe defaults."""
    md_path = profile_path if profile_path is not None else DEFAULT_PROFILE_PATH
    fields = _parse_fields(md_path.read_text()) if md_path.exists() else {}

    printer_name = fields.get("printer") or "Anycubic Kobra S1"
    printer_model = _clean_printer_model(printer_name)
    raw_nozzle_size = fields.get("nozzle size")
    nozzle_mm = _parse_nozzle(raw_nozzle_size)
    raw_nozzle_type = nozzle_type_override or fields.get("nozzle type") or raw_nozzle_size
    nozzle_type = normalize_nozzle_type(raw_nozzle_type)
    materials_csv = fields.get("materials on hand") or ""
    default_material = _canonical_material(materials_csv.split(",")[0] if materials_csv else "PLA")

    return SlicerPrinterConfig(
        printer_name=printer_name,
        printer_model=printer_model,
        printer_settings_id=_derive_printer_settings_id(printer_model, nozzle_mm, nozzle_type),
        build_volume_mm=_parse_build_volume(fields.get("build volume")),
        nozzle_mm=nozzle_mm,
        nozzle_type=nozzle_type,
        slicer=fields.get("slicer") or "Anycubic Slicer Next",
        default_material=default_material,
    )


def _filament_preset_name(printer: SlicerPrinterConfig, material: str) -> str:
    if printer.nozzle_type == "hardened_steel":
        return f"Anycubic {material} - Hardened Steel"
    return f"Anycubic {material} @{printer.printer_model} {printer.nozzle_mm:g} nozzle"


def build_filament_slot(
    material: str,
    color_hex: str,
    printer: SlicerPrinterConfig,
) -> FilamentSlot:
    """Create a FilamentSlot backed by the calibrated material profile catalog."""
    canonical = _canonical_material(material)
    profile = MATERIAL_CATALOG[canonical]
    return FilamentSlot(
        material=canonical,
        color_hex=color_hex.upper(),
        preset_name=_filament_preset_name(printer, canonical),
        profile=profile,
    )


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _load_json_with_inherits(path: Path, seen: Optional[set[Path]] = None) -> dict[str, Any]:
    visited = set() if seen is None else set(seen)
    resolved = path.resolve()
    if resolved in visited or not path.exists():
        return {}
    visited.add(resolved)
    data = _read_json(path)
    parent_name = data.get("inherits")
    if isinstance(parent_name, str) and parent_name.strip():
        parent_path = path.parent / f"{parent_name.strip()}.json"
        if parent_path.exists():
            merged = _load_json_with_inherits(parent_path, visited)
            merged.update(data)
            return merged
    return data


def _find_matching_user_preset(
    user_dir: Path,
    sub_dir: str,
    target_names: Sequence[str],
) -> Optional[Path]:
    for account_dir in sorted(user_dir.iterdir()):
        candidate_dir = account_dir / sub_dir
        if not candidate_dir.is_dir():
            continue
        for name in target_names:
            candidate = candidate_dir / f"{name}.json"
            if candidate.exists():
                return candidate
    return None


def _resolve_system_and_user_machine(presets_root: Path, printer: SlicerPrinterConfig) -> dict[str, Any]:
    sys_machine_dir = presets_root / "system" / "Anycubic" / "machine"
    nozzle_tag = f"{printer.nozzle_mm:g} nozzle"
    sys_file = sys_machine_dir / f"{printer.printer_model} {nozzle_tag}.json"
    base = _load_json_with_inherits(sys_file) if sys_file.exists() else {}

    user_dir = presets_root / "user"
    if user_dir.is_dir():
        user_file = _find_matching_user_preset(user_dir, "machine", [printer.printer_settings_id])
        if user_file is not None:
            base.update(_read_json(user_file))
    return base


def _resolve_user_filament_overrides(
    presets_root: Path,
    printer: SlicerPrinterConfig,
    materials: Sequence[str],
) -> dict[str, dict[str, Any]]:
    user_dir = presets_root / "user"
    sys_fila_dir = presets_root / "system" / "Anycubic" / "filament"
    overrides: dict[str, dict[str, Any]] = {}
    nozzle_tag = f"{printer.nozzle_mm:g} nozzle"

    for raw_mat in materials:
        mat = _canonical_material(raw_mat)
        if mat in overrides:
            continue
        merged: dict[str, Any] = {}
        sys_file = sys_fila_dir / f"Anycubic {mat} @{printer.printer_model} {nozzle_tag}.json"
        if sys_file.exists():
            merged.update(_load_json_with_inherits(sys_file))
        if user_dir.is_dir():
            user_file = _find_matching_user_preset(
                user_dir,
                "filament",
                [_filament_preset_name(printer, mat)],
            )
            if user_file is not None:
                merged.update(_read_json(user_file))
        if merged:
            overrides[mat] = merged
    return overrides


def load_local_slicer_base(
    printer: SlicerPrinterConfig,
    materials: Sequence[str] = (),
    presets_root: Optional[Path] = None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Read matching local Anycubic Slicer Next presets without modifying user files."""
    root = presets_root if presets_root is not None else DEFAULT_PRESETS_ROOT
    if not root.is_dir():
        return {}, {}

    base: dict[str, Any] = _resolve_system_and_user_machine(root, printer)
    proc_file = root / "system" / "Anycubic" / "process" / f"{DEFAULT_PRINT_SETTINGS_ID}.json"
    _PRESET_META_KEYS = (
        "type",
        "from",
        "inherits",
        "name",
        "setting_id",
        "is_custom_defined",
        "instantiation",
        "compatible_printers",
    )
    if proc_file.exists():
        proc_data = _load_json_with_inherits(proc_file)
        for key, value in proc_data.items():
            if key not in _PRESET_META_KEYS:
                base[key] = value

    for meta_key in _PRESET_META_KEYS:
        base.pop(meta_key, None)

    filament_overrides = _resolve_user_filament_overrides(root, printer, materials)
    return base, filament_overrides


def _fmt_num(value: float | int) -> str:
    if isinstance(value, float) and not value.is_integer():
        return f"{value:g}"
    return str(int(value) if isinstance(value, bool) or float(value).is_integer() else value)


def _scalar_override(override: Mapping[str, Any], key: str, fallback: str) -> str:
    raw = override.get(key)
    if isinstance(raw, list) and raw:
        val = raw[0]
    else:
        val = raw
    if val is None or str(val).strip().lower() == "nil":
        return fallback
    return str(val)


def _slot_filament_dict(
    slot: FilamentSlot,
    printer: SlicerPrinterConfig,
    override: Mapping[str, Any],
) -> dict[str, str]:
    p = slot.profile
    brass = p.brass
    hs = p.hardened_steel
    active = p.params_for(printer.nozzle_type)
    is_hs = printer.nozzle_type == "hardened_steel"

    fallbacks: list[tuple[str, str]] = [
        ("filament_settings_id", slot.preset_name),
        ("filament_density", _fmt_num(p.density)),
        ("filament_flow_ratio", _fmt_num(p.flow_ratio)),
        ("filament_max_volumetric_speed", _fmt_num(active.max_volumetric_speed)),
        ("nozzle_temperature_BRASS", _fmt_num(brass.nozzle_temp)),
        ("nozzle_temperature_HS", _fmt_num(hs.nozzle_temp)),
        ("nozzle_temperature_initial_layer_BRASS", _fmt_num(brass.initial_layer_temp)),
        ("nozzle_temperature_initial_layer_HS", _fmt_num(hs.initial_layer_temp)),
        ("nozzle_temperature_range_low", _fmt_num(p.temp_range_low)),
        ("nozzle_temperature_range_low_HS", _fmt_num(p.temp_range_low)),
        ("nozzle_temperature_range_high", _fmt_num(p.temp_range_high)),
        ("nozzle_temperature_range_high_HS", _fmt_num(p.temp_range_high)),
        ("fan_min_speed_BRASS", _fmt_num(brass.fan_min_speed)),
        ("fan_min_speed_HS", _fmt_num(hs.fan_min_speed)),
        ("fan_max_speed_BRASS", _fmt_num(brass.fan_max_speed)),
        ("fan_max_speed_HS", _fmt_num(hs.fan_max_speed)),
        ("fan_cooling_layer_time_BRASS", _fmt_num(brass.fan_cooling_layer_time)),
        ("fan_cooling_layer_time_HS", _fmt_num(hs.fan_cooling_layer_time)),
        ("slow_down_layer_time_BRASS", _fmt_num(brass.slow_down_layer_time)),
        ("slow_down_layer_time_HS", _fmt_num(hs.slow_down_layer_time)),
        ("overhang_fan_speed", _fmt_num(p.overhang_fan_speed)),
        ("close_fan_the_first_x_layers", _fmt_num(p.close_fan_first_layers)),
        ("during_print_exhaust_fan_speed", _fmt_num(p.exhaust_fan_speed)),
        ("additional_cooling_fan_speed", _fmt_num(p.additional_fan_speed)),
        ("textured_plate_temp", _fmt_num(p.bed_temp)),
        ("textured_plate_temp_initial_layer", _fmt_num(p.bed_temp_initial)),
        ("hot_plate_temp", _fmt_num(p.bed_temp)),
        ("hot_plate_temp_initial_layer", _fmt_num(p.bed_temp_initial)),
        ("pressure_advance", _fmt_num(p.pressure_advance)),
        ("enable_pressure_advance", "1" if p.enable_pressure_advance else "0"),
        ("filament_retraction_length", _fmt_num(p.retraction_length)),
        ("filament_retraction_speed", _fmt_num(p.retraction_speed)),
    ]
    result = {key: _scalar_override(override, key, default) for key, default in fallbacks}

    active_pairs = [
        ("nozzle_temperature", "nozzle_temperature_HS", _fmt_num(active.nozzle_temp)),
        ("nozzle_temperature_initial_layer", "nozzle_temperature_initial_layer_HS",
         _fmt_num(active.initial_layer_temp)),
        ("fan_min_speed", "fan_min_speed_HS", _fmt_num(active.fan_min_speed)),
        ("fan_max_speed", "fan_max_speed_HS", _fmt_num(active.fan_max_speed)),
        ("fan_cooling_layer_time", "fan_cooling_layer_time_HS", _fmt_num(active.fan_cooling_layer_time)),
        ("slow_down_layer_time", "slow_down_layer_time_HS", _fmt_num(active.slow_down_layer_time)),
    ]
    for base_key, hs_key, default in active_pairs:
        source_key = hs_key if is_hs else base_key
        result[base_key] = _scalar_override(override, source_key, default)

    result["filament_ids"] = p.filament_id
    result["filament_type"] = slot.material
    result["filament_colour"] = slot.color_hex
    return result


def _stringify_setting_value(value: Any) -> Any:
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return _fmt_num(value)
    if isinstance(value, list):
        return [_stringify_setting_value(item) for item in value]
    return str(value)


def _apply_multi_filament_arrays(
    cfg: dict[str, Any],
    slots: Sequence[FilamentSlot],
    printer: SlicerPrinterConfig,
    user_filament_overrides: Mapping[str, Mapping[str, Any]],
) -> None:
    per_slot_dicts = [
        _slot_filament_dict(slot, printer, user_filament_overrides.get(slot.material, {}))
        for slot in slots
    ]
    array_keys = tuple(per_slot_dicts[0].keys())
    for key in array_keys:
        cfg[key] = [entry[key] for entry in per_slot_dicts]

    slot_count = len(slots)
    cfg["filament_map"] = ["1"] * slot_count
    cfg["flush_volumes_vector"] = ["140"] * (2 * slot_count)
    cfg["flush_volumes_matrix"] = [
        "0" if i == j else "280"
        for i in range(slot_count)
        for j in range(slot_count)
    ]


def build_project_settings(
    printer: SlicerPrinterConfig,
    slots: Sequence[FilamentSlot],
    process_settings: Optional[Mapping[str, Any]] = None,
    base_config: Optional[Mapping[str, Any]] = None,
    user_filament_overrides: Optional[Mapping[str, Mapping[str, Any]]] = None,
) -> dict[str, Any]:
    """Build a resolved BambuStudio / AnycubicSlicerNext project_settings.config dict."""
    if not slots:
        slots = [build_filament_slot(printer.default_material, "#F5F5F0", printer)]

    cfg: dict[str, Any] = dict(base_config or {})
    bx, by, bz = printer.build_volume_mm

    cfg.update(DEFAULT_PROCESS_SETTINGS)
    if base_config:
        for k, v in base_config.items():
            cfg[k] = v

    cfg.pop("compatible_printers", None)
    cfg["from"] = "project"
    cfg["name"] = "project_settings"
    cfg["version"] = "2.0.0.7"
    cfg["printer_model"] = printer.printer_model
    cfg["printer_settings_id"] = printer.printer_settings_id
    cfg["nozzle_diameter"] = [_fmt_num(printer.nozzle_mm)]
    cfg["nozzle_type"] = printer.nozzle_type
    cfg["printable_area"] = ["0x0", f"{_fmt_num(bx)}x0", f"{_fmt_num(bx)}x{_fmt_num(by)}", f"0x{_fmt_num(by)}"]
    cfg["printable_height"] = _fmt_num(bz)
    cfg["curr_bed_type"] = str(cfg.get("curr_bed_type") or "Textured PEI Plate")
    print_base = str(cfg.get("print_settings_id") or DEFAULT_PRINT_SETTINGS_ID)
    cfg["print_settings_id"] = print_base
    machine_base = f"{printer.printer_model} {_fmt_num(printer.nozzle_mm)} nozzle"
    cfg["print_compatible_printers"] = (
        [machine_base, printer.printer_settings_id]
        if printer.printer_settings_id != machine_base
        else [machine_base]
    )
    cfg["inherits_group"] = [
        print_base,
        *[f"Anycubic {slot.material} @{machine_base}" for slot in slots],
        machine_base,
    ]

    _apply_multi_filament_arrays(cfg, slots, printer, user_filament_overrides or {})

    override_keys: list[str] = []
    if process_settings:
        for raw_key, raw_val in process_settings.items():
            key = str(raw_key)
            if key == "print_settings_id":
                cfg[key] = str(raw_val)
                continue
            cfg[key] = _stringify_setting_value(raw_val)
            override_keys.append(key)

    cfg["different_settings_to_system"] = [";".join(sorted(override_keys)), "", ""]
    return cfg
