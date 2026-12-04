#!/usr/bin/env python3
"""
Write a colored 3MF file from a set of meshes, each with a material + color.

STL is geometry-only (no color/material). 3MF carries both. The 3MF Core spec
represents a material as a <base name=... displaycolor="#RRGGBB"> entry inside a
<basematerials> group; the `name` attribute is where we record the material type
(e.g. "PLA", "PETG", "TPU"), and `displaycolor` is the preview color.

This module:
  * exports write_3mf(meshes, output_path) — the shared writer every generator
    uses. Each mesh entry is {"mesh": trimesh, "color": (r,g,b), "name": "PLA"}.
  * has a CLI that converts one or more STL files (with --material/--color) into
    a single 3MF — used by FreeCAD/agent-driven commands that produce STLs.

No third-party deps: zipfile + xml.etree only (trimesh's own 3MF exporter drops
color, so we write the archive by hand).

Usage (as a library):
    from three_mf import write_3mf
    write_3mf([{"mesh": m, "color": (255,0,0), "name": "PLA"}], "out.3mf")

Usage (as a CLI):
    .venv/bin/python3 scripts/three_mf.py out.3mf \
        --stl part.stl --material PLA [--color 255,0,0] \
        --stl other.stl --material PETG
"""

import argparse
import io
import sys
import xml.etree.ElementTree as ET
import zipfile

NS_MODEL = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"

ET.register_namespace("", NS_MODEL)


# Predefined preview colors per material (natural/commonly-associated hues),
# used when a single-color command needs a sensible default. Overridable.
MATERIAL_COLORS = {
    "PLA": (245, 245, 240),   # natural / off-white
    "PETG": (59, 130, 246),   # translucent blue
    "TPU": (17, 17, 17),      # black
    "ABS": (220, 220, 220),   # light grey
    "NYLON": (200, 200, 200), # off-white
}


def _q(tag):
    return "{%s}%s" % (NS_MODEL, tag)


def _hex_color(rgb):
    return "#%02X%02X%02X" % tuple(int(c) for c in rgb)


def _parse_str_color(value):
    text = value.strip()
    if text.startswith("#") and len(text) == 7:
        return tuple(int(text[i:i + 2], 16) for i in (1, 3, 5))
    if "," in text:
        parts = text.split(",")
        if len(parts) == 3:
            return tuple(int(p) for p in parts)
    return None


def parse_color(value):
    """Parse 'r,g,b' (or '#RRGGBB' or a name) into an (r,g,b) tuple."""
    if value is None:
        return None
    if isinstance(value, str):
        return _parse_str_color(value)
    if isinstance(value, (list, tuple)) and len(value) == 3:
        return tuple(int(c) for c in value)
    return None


def _append_basematerials(resources, meshes):
    mat = ET.SubElement(resources, _q("basematerials"))
    mat.set("id", "1")
    for i, entry in enumerate(meshes):
        base = ET.SubElement(mat, _q("base"))
        base.set("name", entry.get("name") or ("material%d" % i))
        base.set("displaycolor", _hex_color(entry["color"]))


def _append_mesh_vertices(mesh_el, vertices):
    verts = ET.SubElement(mesh_el, _q("vertices"))
    for v in vertices:
        vx = ET.SubElement(verts, _q("vertex"))
        vx.set("x", "%.6f" % float(v[0]))
        vx.set("y", "%.6f" % float(v[1]))
        vx.set("z", "%.6f" % float(v[2]))


def _append_mesh_triangles(mesh_el, faces):
    tris = ET.SubElement(mesh_el, _q("triangles"))
    for f in faces:
        t = ET.SubElement(tris, _q("triangle"))
        t.set("v1", str(int(f[0])))
        t.set("v2", str(int(f[1])))
        t.set("v3", str(int(f[2])))


def _append_object(resources, build, index, entry):
    mesh = entry["mesh"]
    oid = index + 1
    obj = ET.SubElement(resources, _q("object"))
    obj.set("id", str(oid))
    obj.set("type", "model")
    obj.set("pid", "1")        # reference the basematerials group
    obj.set("pindex", str(index))  # which <base> entry

    mesh_el = ET.SubElement(obj, _q("mesh"))
    _append_mesh_vertices(mesh_el, mesh.vertices)
    _append_mesh_triangles(mesh_el, mesh.faces)

    item = ET.SubElement(build, _q("item"))
    item.set("objectid", str(oid))


def _build_model_xml(meshes):
    root = ET.Element(_q("model"))
    root.set("unit", "millimeter")
    resources = ET.SubElement(root, _q("resources"))
    build = ET.SubElement(root, _q("build"))
    _append_basematerials(resources, meshes)
    for i, entry in enumerate(meshes):
        _append_object(resources, build, i, entry)

    buf = io.BytesIO()
    ET.ElementTree(root).write(buf, encoding="utf-8", xml_declaration=True)
    return buf.getvalue()


def write_3mf(meshes, output_path):
    """Write a colored 3MF.

    meshes: list of dicts:
        {"mesh": trimesh.Trimesh, "color": (r,g,b), "name": "PLA"}
    The `name` is the material type recorded in the file; `color` is its
    display color. Each mesh becomes one object with its own material.
    """
    model_xml = _build_model_xml(meshes)

    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Types xmlns="%s">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
        '</Types>' % NS_CT
    ).encode("utf-8")

    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="%s">'
        '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
        '</Relationships>' % NS_REL
    ).encode("utf-8")

    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("3D/3dmodel.model", model_xml)

    return output_path


def _parse_args(argv):
    ap = argparse.ArgumentParser(description="Combine STLs into a colored 3MF")
    ap.add_argument("output", type=str, help="Output .3mf path")
    ap.add_argument("--stl", action="append", default=[], help="Input STL path (repeatable)")
    ap.add_argument("--material", action="append", default=[], help="Material name per STL (repeatable)")
    ap.add_argument("--color", action="append", default=[], help="Optional 'r,g,b' per STL (repeatable)")
    return ap.parse_args(argv)


def _load_mesh_entries(args):
    import trimesh

    entries = []
    for i, stl_path in enumerate(args.stl):
        mesh = trimesh.load(stl_path, force="mesh")
        material = (args.material[i] if i < len(args.material) else "PLA").upper()
        raw_color = args.color[i] if i < len(args.color) else None
        color = parse_color(raw_color) or MATERIAL_COLORS.get(material, (220, 220, 220))
        entries.append({"mesh": mesh, "color": color, "name": material})
    return entries


def main(argv=None):
    args = _parse_args(argv)
    if not args.stl:
        sys.exit("at least one --stl is required")

    meshes = _load_mesh_entries(args)
    write_3mf(meshes, args.output)
    print(f"wrote {args.output} with {len(meshes)} object(s)", file=sys.stderr)
    print(args.output)


if __name__ == "__main__":
    main()
