#!/usr/bin/env python3
"""
Write a colored 3MF file from a set of meshes, each with an assigned color.

STL is geometry-only (no color/material), which is why the multi-color
features (painter, name-sign) previously emitted separate STLs + a sidecar
palette.json. 3MF is the modern format that carries per-part color inside the
file, so a slicer can load the parts with their colors directly.

This module writes a spec-correct 3MF archive (zip) by hand, using only the
standard library. It does NOT use trimesh's 3MF exporter (which drops color).

How color is attached (3MF CORE spec, not the materials extension):
  * A <basematerials> group holds one <base name=... displaycolor="#RRGGBB">
    entry per color.
  * Each <object> carries pid="<basematerials id>" and pindex="<index>" to
    assign that material to the whole object.
  * <build><item objectid="..."/> places each object.

So a 2-part model with red + blue parts is:
    <resources>
      <object id="1" type="model" pid="1" pindex="0"><mesh>...</mesh></object>
      <object id="2" type="model" pid="1" pindex="1"><mesh>...</mesh></object>
      <basematerials id="1">
        <base name="red"  displaycolor="#FF0000"/>
        <base name="blue" displaycolor="#0000FF"/>
      </basematerials>
    </resources>
    <build>
      <item objectid="1"/>
      <item objectid="2"/>
    </build>
"""

import io
import xml.etree.ElementTree as ET
import zipfile

NS_MODEL = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"

ET.register_namespace("", NS_MODEL)


def _q(tag):
    return "{%s}%s" % (NS_MODEL, tag)


def _hex_color(rgb):
    return "#%02X%02X%02X" % tuple(int(c) for c in rgb)


def write_3mf(meshes, output_path):
    """Write a colored 3MF.

    meshes: list of dicts: {"mesh": trimesh.Trimesh, "color": (r, g, b)}.
    Each mesh becomes one object; its whole surface gets the given color.
    """
    root = ET.Element(_q("model"))
    root.set("unit", "millimeter")

    resources = ET.SubElement(root, _q("resources"))
    build = ET.SubElement(root, _q("build"))

    # One basematerials group with one <base> per color.
    mat = ET.SubElement(resources, _q("basematerials"))
    mat.set("id", "1")
    for i, entry in enumerate(meshes):
        base = ET.SubElement(mat, _q("base"))
        base.set("name", "color%d" % i)
        base.set("displaycolor", _hex_color(entry["color"]))

    # One object per mesh, referencing basematerials[1] index i.
    for i, entry in enumerate(meshes):
        mesh = entry["mesh"]
        oid = i + 1

        obj = ET.SubElement(resources, _q("object"))
        obj.set("id", str(oid))
        obj.set("type", "model")
        obj.set("pid", "1")       # reference the basematerials group
        obj.set("pindex", str(i))  # which <base> entry

        mesh_el = ET.SubElement(obj, _q("mesh"))
        verts = ET.SubElement(mesh_el, _q("vertices"))
        for v in mesh.vertices:
            vx = ET.SubElement(verts, _q("vertex"))
            vx.set("x", "%.6f" % float(v[0]))
            vx.set("y", "%.6f" % float(v[1]))
            vx.set("z", "%.6f" % float(v[2]))
        tris = ET.SubElement(mesh_el, _q("triangles"))
        for f in mesh.faces:
            t = ET.SubElement(tris, _q("triangle"))
            t.set("v1", str(int(f[0])))
            t.set("v2", str(int(f[1])))
            t.set("v3", str(int(f[2])))

        item = ET.SubElement(build, _q("item"))
        item.set("objectid", str(oid))

    # Serialize the model XML.
    tree = ET.ElementTree(root)
    buf = io.BytesIO()
    tree.write(buf, encoding="utf-8", xml_declaration=True)
    model_xml = buf.getvalue()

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


if __name__ == "__main__":
    import trimesh

    red = trimesh.creation.box()
    red.apply_translation([-2, 0, 0])
    blue = trimesh.creation.box()
    blue.apply_translation([2, 0, 0])

    out = write_3mf(
        [{"mesh": red, "color": (255, 0, 0)},
         {"mesh": blue, "color": (0, 0, 255)}],
        "/tmp/test_colors.3mf",
    )
    print("wrote", out)

    with zipfile.ZipFile(out) as z:
        model = z.read("3D/3dmodel.model").decode("utf-8")
    print("has basematerials:", "basematerials" in model)
    print("has displaycolor:", "displaycolor" in model)
    print("has FF0000:", "FF0000" in model, "| has 0000FF:", "0000FF" in model)
    print("has pid/pindex:", 'pid="1"' in model and "pindex" in model)
    print("no component:", "<component" not in model)
