#!/usr/bin/env python3
"""
Write a colored 3MF project archive with embedded slicer, filament, and nozzle settings.

Each output .3mf is both valid 3MF Core (carrying `<basematerials>` colour and
material names) and a BambuStudio / Anycubic Slicer Next project archive carrying
complete `Metadata/project_settings.config`, `Metadata/model_settings.config`,
and `Metadata/slice_info.config` metadata. Even for multi-filament projects,
per-filament parameters and both Brass (`_BRASS`) and Hardened Steel (`_HS`)
nozzle configurations are stored for every filament slot.

Usage (as a library):
    from three_mf import write_3mf
    write_3mf([{"mesh": m, "color": (255, 0, 0), "name": "PLA"}], "out.3mf")

Usage (as a CLI):
    .venv/bin/python3 scripts/three_mf.py out.3mf \
        --stl part.stl --material PETG [--color 254,209,65] \
        [--process-settings '{"wall_loops": 3}']
"""

import argparse
import io
import json
import sys
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts import slicer_settings  # noqa: E402

NS_MODEL = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
NS_PROD = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
NS_BAMBU = "http://schemas.bambulab.com/package/2021"
NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"

ET.register_namespace("", NS_MODEL)
ET.register_namespace("p", NS_PROD)
ET.register_namespace("BambuStudio", NS_BAMBU)

MATERIAL_COLORS = {
    "PLA": (245, 245, 240),   # natural / off-white
    "PETG": (59, 130, 246),   # translucent blue
    "TPU": (17, 17, 17),      # black
    "ABS": (220, 220, 220),   # light grey
    "NYLON": (200, 200, 200), # off-white
}

_CONTENT_TYPES_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    f'<Types xmlns="{NS_CT}">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
    '<Default Extension="png" ContentType="image/png"/>'
    '<Default Extension="gcode" ContentType="text/x.gcode"/>'
    "</Types>"
).encode("utf-8")

_ROOT_RELS_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    f'<Relationships xmlns="{NS_REL}">'
    '<Relationship Target="/3D/3dmodel.model" Id="rel-1" '
    'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
    "</Relationships>"
).encode("utf-8")

_SLICE_INFO_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    "<config>\n"
    "  <header>\n"
    '    <header_item key="X-ACNext-Client-Type" value="slicer"/>\n'
    '    <header_item key="X-ACNext-Client-Version" value="2.0.0.7"/>\n'
    "  </header>\n"
    "</config>\n"
).encode("utf-8")


def _q(tag: str, ns: str = NS_MODEL) -> str:
    return f"{{{ns}}}{tag}"


def _hex_color(rgb: Sequence[int]) -> str:
    return "#%02X%02X%02X" % tuple(int(c) for c in rgb)


def _parse_str_color(value: str) -> Optional[tuple[int, int, int]]:
    text = value.strip()
    if text.startswith("#") and len(text) == 7:
        return (int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16))
    if "," in text:
        parts = text.split(",")
        if len(parts) == 3:
            return (int(parts[0]), int(parts[1]), int(parts[2]))
    return None


def parse_color(value: Any) -> Optional[tuple[int, int, int]]:
    """Parse 'r,g,b' (or '#RRGGBB' or an RGB sequence) into an (r,g,b) tuple."""
    if value is None:
        return None
    if isinstance(value, str):
        return _parse_str_color(value)
    if isinstance(value, (list, tuple)) and len(value) == 3:
        return (int(value[0]), int(value[1]), int(value[2]))
    return None


def _uuid(index: int, salt: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_OID, f"3d-printing-assistant:{salt}:{index}"))


def _resolve_slots_and_parts(
    meshes: Sequence[Mapping[str, Any]],
    printer: slicer_settings.SlicerPrinterConfig,
) -> tuple[list[slicer_settings.FilamentSlot], list[dict[str, Any]]]:
    slots: list[slicer_settings.FilamentSlot] = []
    slot_lookup: dict[tuple[str, str], int] = {}
    parts: list[dict[str, Any]] = []

    for idx, entry in enumerate(meshes):
        material = str(entry.get("name") or printer.default_material or "PLA").strip().upper()
        rgb = parse_color(entry.get("color")) or MATERIAL_COLORS.get(material, (220, 220, 220))
        hex_col = _hex_color(rgb)
        slot_key = (material, hex_col)
        if slot_key not in slot_lookup:
            slot_lookup[slot_key] = len(slots)
            slots.append(slicer_settings.build_filament_slot(material, hex_col, printer))

        parts.append(
            {
                "mesh": entry["mesh"],
                "material": material,
                "color_hex": hex_col,
                "slot_index": slot_lookup[slot_key],
                "part_name": str(entry.get("part_name") or f"part_{idx + 1}"),
            }
        )
    return slots, parts


def _compute_plate_transforms(
    parts: Sequence[Mapping[str, Any]],
    bed_volume_mm: tuple[float, float, float],
) -> list[dict[str, Any]]:
    all_mins = np.min([p["mesh"].bounds[0] for p in parts], axis=0)
    all_maxs = np.max([p["mesh"].bounds[1] for p in parts], axis=0)
    plate_shift = np.array([
        bed_volume_mm[0] / 2.0 - float(all_mins[0] + all_maxs[0]) / 2.0,
        bed_volume_mm[1] / 2.0 - float(all_mins[1] + all_maxs[1]) / 2.0,
        -float(all_mins[2]),
    ])

    placed: list[dict[str, Any]] = []
    for idx, part in enumerate(parts):
        mesh = part["mesh"]
        center = (mesh.bounds[0] + mesh.bounds[1]) / 2.0
        local_verts = mesh.vertices - center
        world_center = center + plate_shift
        placed.append(
            {
                **part,
                "object_path": f"/3D/Objects/Object_{idx + 1}.model",
                "wrapper_id": 2 * idx + 2,
                "part_id": 2 * idx + 1,
                "local_verts": local_verts,
                "faces": mesh.faces,
                "tx": float(world_center[0]),
                "ty": float(world_center[1]),
                "tz": float(world_center[2]),
            }
        )
    return placed


def _build_submodel_xml(part: Mapping[str, Any], idx: int) -> bytes:
    root = ET.Element(_q("model"), {"unit": "millimeter", "requiredextensions": "p"})
    root.set("{http://www.w3.org/XML/1998/namespace}lang", "en-US")
    meta = ET.SubElement(root, _q("metadata"), {"name": "BambuStudio:3mfVersion"})
    meta.text = "1"
    resources = ET.SubElement(root, _q("resources"))
    obj = ET.SubElement(
        resources,
        _q("object"),
        {
            "id": str(part["part_id"]),
            _q("UUID", NS_PROD): _uuid(idx, "subobj"),
            "type": "model",
        },
    )
    mesh_el = ET.SubElement(obj, _q("mesh"))

    verts_el = ET.SubElement(mesh_el, _q("vertices"))
    for v in part["local_verts"]:
        ET.SubElement(
            verts_el,
            _q("vertex"),
            {"x": "%.6f" % float(v[0]), "y": "%.6f" % float(v[1]), "z": "%.6f" % float(v[2])},
        )

    tris_el = ET.SubElement(mesh_el, _q("triangles"))
    for f in part["faces"]:
        ET.SubElement(
            tris_el,
            _q("triangle"),
            {"v1": str(int(f[0])), "v2": str(int(f[1])), "v3": str(int(f[2]))},
        )

    buf = io.BytesIO()
    ET.ElementTree(root).write(buf, encoding="utf-8", xml_declaration=True)
    return buf.getvalue()


def _build_main_model_xml(
    slots: Sequence[slicer_settings.FilamentSlot],
    placed: Sequence[Mapping[str, Any]],
) -> bytes:
    root = ET.Element(_q("model"), {"unit": "millimeter", "requiredextensions": "p"})
    root.set("{http://www.w3.org/XML/1998/namespace}lang", "en-US")

    for name, val in (("Application", "BambuStudio-2.0.0.7"), ("BambuStudio:3mfVersion", "1")):
        meta = ET.SubElement(root, _q("metadata"), {"name": name})
        meta.text = val

    resources = ET.SubElement(root, _q("resources"))
    basemats = ET.SubElement(resources, _q("basematerials"), {"id": "1"})
    for slot in slots:
        ET.SubElement(basemats, _q("base"), {"name": slot.material, "displaycolor": slot.color_hex})

    build = ET.SubElement(root, _q("build"), {_q("UUID", NS_PROD): _uuid(0, "build")})
    for idx, part in enumerate(placed):
        oid = str(part["wrapper_id"])
        obj = ET.SubElement(
            resources,
            _q("object"),
            {
                "id": oid,
                _q("UUID", NS_PROD): _uuid(idx, "obj"),
                "type": "model",
                "pid": "1",
                "pindex": str(part["slot_index"]),
            },
        )
        comps = ET.SubElement(obj, _q("components"))
        ET.SubElement(
            comps,
            _q("component"),
            {
                _q("path", NS_PROD): part["object_path"],
                "objectid": str(part["part_id"]),
                _q("UUID", NS_PROD): _uuid(idx, "comp"),
                "transform": "1 0 0 0 1 0 0 0 1 0 0 0",
            },
        )
        ET.SubElement(
            build,
            _q("item"),
            {
                "objectid": oid,
                _q("UUID", NS_PROD): _uuid(idx, "item"),
                "transform": "1 0 0 0 1 0 0 0 1 %.6f %.6f %.6f" % (part["tx"], part["ty"], part["tz"]),
                "printable": "1",
            },
        )

    buf = io.BytesIO()
    ET.ElementTree(root).write(buf, encoding="utf-8", xml_declaration=True)
    return buf.getvalue()


def _build_model_rels_xml(placed: Sequence[Mapping[str, Any]]) -> bytes:
    items = "".join(
        f'<Relationship Target="{part["object_path"]}" Id="rel-{idx + 1}" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
        for idx, part in enumerate(placed)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<Relationships xmlns="{NS_REL}">{items}</Relationships>'
    ).encode("utf-8")


def _build_model_settings_xml(
    placed: Sequence[Mapping[str, Any]],
    slot_count: int,
) -> bytes:
    config = ET.Element("config")
    for part in placed:
        obj = ET.SubElement(config, "object", {"id": str(part["wrapper_id"])})
        ET.SubElement(obj, "metadata", {"key": "name", "value": part["part_name"]})
        ET.SubElement(obj, "metadata", {"key": "extruder", "value": str(part["slot_index"] + 1)})
        part_el = ET.SubElement(obj, "part", {"id": str(part["part_id"]), "subtype": "normal_part"})
        ET.SubElement(part_el, "metadata", {"key": "name", "value": part["part_name"]})
        ET.SubElement(part_el, "metadata", {"key": "matrix", "value": "1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"})
        ET.SubElement(part_el, "metadata", {"key": "source_file", "value": part["part_name"]})
        ET.SubElement(part_el, "metadata", {"key": "source_object_id", "value": "0"})
        ET.SubElement(part_el, "metadata", {"key": "source_volume_id", "value": "0"})

    plate = ET.SubElement(config, "plate")
    ET.SubElement(plate, "metadata", {"key": "plater_id", "value": "1"})
    ET.SubElement(plate, "metadata", {"key": "plater_name", "value": ""})
    ET.SubElement(plate, "metadata", {"key": "locked", "value": "false"})
    ET.SubElement(plate, "metadata", {"key": "filament_map_mode", "value": "Auto For Flush"})
    ET.SubElement(plate, "metadata", {"key": "filament_maps", "value": " ".join(["1"] * max(1, slot_count))})
    for idx, part in enumerate(placed):
        inst = ET.SubElement(plate, "model_instance")
        ET.SubElement(inst, "metadata", {"key": "object_id", "value": str(part["wrapper_id"])})
        ET.SubElement(inst, "metadata", {"key": "instance_id", "value": "0"})
        ET.SubElement(inst, "metadata", {"key": "identify_id", "value": str(idx + 1)})

    ET.SubElement(config, "assemble")
    buf = io.BytesIO()
    ET.ElementTree(config).write(buf, encoding="utf-8", xml_declaration=True)
    return buf.getvalue()


def write_3mf(
    meshes: Sequence[Mapping[str, Any]],
    output_path: str | Path,
    *,
    profile_path: Optional[Path] = None,
    process_settings: Optional[Mapping[str, Any]] = None,
    nozzle_type: Optional[str] = None,
    use_local_slicer_presets: bool = True,
) -> str | Path:
    """Write a colored 3MF archive with embedded printer, process, filament, and nozzle settings."""
    printer = slicer_settings.load_slicer_profile(
        profile_path=profile_path,
        nozzle_type_override=nozzle_type,
    )
    slots, parts = _resolve_slots_and_parts(meshes, printer)
    placed = _compute_plate_transforms(parts, printer.build_volume_mm)

    base_config: dict[str, Any] = {}
    user_filament_overrides: dict[str, dict[str, Any]] = {}
    if use_local_slicer_presets:
        base_config, user_filament_overrides = slicer_settings.load_local_slicer_base(
            printer,
            materials=[slot.material for slot in slots],
        )

    project_cfg = slicer_settings.build_project_settings(
        printer=printer,
        slots=slots,
        process_settings=process_settings,
        base_config=base_config,
        user_filament_overrides=user_filament_overrides,
    )

    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _CONTENT_TYPES_XML)
        zf.writestr("_rels/.rels", _ROOT_RELS_XML)
        zf.writestr("3D/3dmodel.model", _build_main_model_xml(slots, placed))
        zf.writestr("3D/_rels/3dmodel.model.rels", _build_model_rels_xml(placed))
        for idx, part in enumerate(placed):
            zf.writestr(part["object_path"].lstrip("/"), _build_submodel_xml(part, idx))
        zf.writestr("Metadata/project_settings.config", json.dumps(project_cfg, indent=4).encode("utf-8"))
        zf.writestr("Metadata/model_settings.config", _build_model_settings_xml(placed, len(slots)))
        zf.writestr("Metadata/slice_info.config", _SLICE_INFO_XML)

    return output_path


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Combine STLs into a colored 3MF with embedded slicer settings")
    ap.add_argument("output", type=str, help="Output .3mf path")
    ap.add_argument("--stl", action="append", default=[], help="Input STL path (repeatable)")
    ap.add_argument("--material", action="append", default=[], help="Material name per STL (repeatable)")
    ap.add_argument("--color", action="append", default=[], help="Optional 'r,g,b' or '#RRGGBB' per STL")
    ap.add_argument("--part-name", action="append", default=[], help="Optional part name per STL")
    ap.add_argument("--profile", type=Path, default=None, help="Path to printer-profile.md")
    ap.add_argument("--nozzle-type", type=str, default=None, help="Nozzle type override (brass|hardened_steel)")
    ap.add_argument(
        "--process-settings",
        type=str,
        default=None,
        help="JSON object or path to JSON file of process setting overrides",
    )
    ap.add_argument(
        "--no-local-presets",
        action="store_true",
        help="Do not read Anycubic Slicer Next presets from the user Application Support directory",
    )
    return ap.parse_args(argv)


def _load_process_settings_arg(raw_arg: Optional[str]) -> Optional[dict[str, Any]]:
    if not raw_arg:
        return None
    stripped = raw_arg.strip()
    if stripped.startswith("{"):
        loaded = json.loads(stripped)
        return loaded if isinstance(loaded, dict) else None
    loaded = json.loads(Path(stripped).read_text())
    return loaded if isinstance(loaded, dict) else None


def _load_mesh_entries(args: argparse.Namespace) -> list[dict[str, Any]]:
    import trimesh

    entries = []
    for i, stl_path in enumerate(args.stl):
        mesh = trimesh.load(stl_path, force="mesh")
        material = (args.material[i] if i < len(args.material) else "PLA").upper()
        raw_color = args.color[i] if i < len(args.color) else None
        color = parse_color(raw_color) or MATERIAL_COLORS.get(material, (220, 220, 220))
        part_name = args.part_name[i] if i < len(args.part_name) else Path(stl_path).stem
        entries.append({"mesh": mesh, "color": color, "name": material, "part_name": part_name})
    return entries


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = _parse_args(argv)
    if not args.stl:
        sys.exit("at least one --stl is required")

    meshes = _load_mesh_entries(args)
    process_settings = _load_process_settings_arg(args.process_settings)
    write_3mf(
        meshes,
        args.output,
        profile_path=args.profile,
        process_settings=process_settings,
        nozzle_type=args.nozzle_type,
        use_local_slicer_presets=not args.no_local_presets,
    )
    print(f"wrote {args.output} with {len(meshes)} object(s)", file=sys.stderr)
    print(args.output)


if __name__ == "__main__":
    main()
