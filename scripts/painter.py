#!/usr/bin/env python3
"""
Convert an image into per-color 3D bodies for multi-color printing.

Algorithm (deterministic, no AI):
  1. Downscale the image so the longest side is <= max_px (default 256).
  2. k-means cluster the pixels into K colors (K <= 4, the ACE unit's limit).
  3. Morphologically clean each color's mask (drop speckle islands, close gaps).
  4. Identify the background color (the one touching the image corners / most
     border pixels). For every non-background color, extrude its connected
     regions into solid prisms. For the background, the prism is the full
     footprint rectangle MINUS the union of all other colors' regions.
  5. Emit one watertight STL per color plus palette.json.

The colors are complementary (k-means assigns every pixel to one color), so the
per-color STLs together tile the full footprint into a flat multi-color slab of
`base_mm` thickness, with each color region raised by `depth_mm` above a shared
bottom. This is exactly what a multi-color flat print (sign, badge, logo) needs.

Usage:
    .venv/bin/python3 scripts/painter.py <image> \
        --output-dir <dir> [--colors K] [--width-mm W] [--base-mm B] [--depth-mm D]

Dependencies (in the .venv/ setup.sh creates): numpy, scipy, scikit-image, shapely,
trimesh, mapbox-earcut (for polygon triangulation).
"""

import argparse
import json
import os
import sys

import numpy as np
import trimesh
from PIL import Image
from scipy import ndimage
from scipy.cluster.vq import kmeans2
from shapely.geometry import LinearRing, Polygon
from skimage import measure
from skimage.morphology import closing, disk

# Local colored-3MF writer (same repo).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from three_mf import write_3mf  # noqa: E402


def quantize(img_rgb, k):
    """k-means cluster image pixels; return (labels HxW, centers Kx3)."""
    h, w, _ = img_rgb.shape
    flat = img_rgb.reshape(-1, 3).astype(np.float64)
    centers, labels = kmeans2(flat, k, minit="++", seed=0)
    centers = centers.astype(np.float64)
    return labels.reshape(h, w), centers


def cleanup_mask(mask, min_region_px=30):
    """Remove speckle islands and close small gaps in a binary mask."""
    labeled, n = ndimage.label(mask)
    if n == 0:
        return mask.astype(bool)
    sizes = ndimage.sum(mask, labeled, range(1, n + 1))
    keep_ids = np.nonzero(sizes >= min_region_px)[0] + 1
    cleaned = np.isin(labeled, keep_ids)
    cleaned = closing(cleaned, disk(2))
    return cleaned.astype(bool)


def background_color(labels, k):
    """Return the color index whose pixels most touch the image border."""
    border_pixels = np.concatenate(
        [labels[0, :], labels[-1, :], labels[:, 0], labels[:, -1]]
    )
    counts = np.bincount(border_pixels, minlength=k)
    return int(np.argmax(counts))


def _ring_to_polygon(contour, scale):
    pts = [(float(c) * scale, float(r) * scale) for r, c in contour]
    if len(pts) < 3:
        return None
    ring = LinearRing(pts)
    if not ring.is_valid:
        return None
    return Polygon(ring)


def _largest_contour_polygon(comp, scale):
    contours = measure.find_contours(comp, 0.5)
    candidates = [p for c in contours if (p := _ring_to_polygon(c, scale)) is not None]
    if not candidates:
        return None
    best = max(candidates, key=lambda p: p.area)
    return Polygon(best.exterior)


def component_polygons(mask, scale):
    """Each connected component -> one solid polygon (outer contour, no holes)."""
    labeled, n = ndimage.label(mask)
    polys = [_largest_contour_polygon((labeled == cid).astype(np.uint8), scale) for cid in range(1, n + 1)]
    return [p for p in polys if p is not None and p.is_valid and not p.is_empty]


def _extrude_single_polygon(poly, base_mm, depth_mm):
    try:
        m = trimesh.creation.extrude_polygon(poly, height=depth_mm)
    except Exception:
        return None
    m.merge_vertices()
    trimesh.repair.fix_normals(m)
    m.apply_translation([0, 0, base_mm])
    return m


def _iter_valid_polygons(geom):
    if geom is None or geom.is_empty:
        return
    parts = geom.geoms if hasattr(geom, "geoms") else [geom]
    for poly in parts:
        if poly.geom_type == "Polygon" and not poly.is_empty:
            yield poly


def extrude_polygons(polygons, base_mm, depth_mm):
    """Extrude polygons (or MultiPolygons) into prisms at z in [base, base+depth]."""
    meshes = [
        mesh
        for geom in polygons
        for poly in _iter_valid_polygons(geom)
        if (mesh := _extrude_single_polygon(poly, base_mm, depth_mm)) is not None
    ]
    return trimesh.util.concatenate(meshes) if meshes else None


def _parse_args(argv):
    ap = argparse.ArgumentParser(description="Image -> per-color 3D bodies")
    ap.add_argument("image", type=str, help="Path to the input image")
    ap.add_argument("--output-dir", type=str, required=True)
    ap.add_argument("--colors", type=int, default=2)
    ap.add_argument("--width-mm", type=float, default=100.0)
    ap.add_argument("--base-mm", type=float, default=2.0)
    ap.add_argument("--depth-mm", type=float, default=1.5)
    ap.add_argument("--max-px", type=int, default=256)
    return ap.parse_args(argv)


def _load_scaled_array(image_path, max_px):
    img = Image.open(image_path).convert("RGB")
    w, h = img.size
    longest = max(w, h)
    if longest > max_px:
        ratio = max_px / longest
        img = img.resize((max(1, int(w * ratio)), max(1, int(h * ratio))), Image.LANCZOS)
    return np.array(img)


def _compute_background_poly(footprint, fg_polys_by_color):
    fg_union = None
    for polys in fg_polys_by_color.values():
        for p in polys:
            fg_union = p if fg_union is None else fg_union.union(p)
    return footprint.difference(fg_union) if fg_union is not None else footprint


def _export_color_body(output_dir, idx, polys, args, centers, role):
    mesh = extrude_polygons(polys, args.base_mm, args.depth_mm)
    if mesh is not None:
        mesh.export(os.path.join(output_dir, f"color_{idx:02d}.stl"))
    elif role == "foreground":
        print(f"note: color {idx} produced no region, skipped", file=sys.stderr)
    entry = {"index": idx, "rgb": [round(float(c), 1) for c in centers[idx]], "role": role}
    return entry, mesh


def _write_colored_3mf(output_dir, palette, color_meshes, centers):
    colored = [
        {"mesh": color_meshes[p["index"]], "color": [int(round(c)) for c in centers[p["index"]]]}
        for p in palette
        if p["index"] in color_meshes
    ]
    if colored:
        write_3mf(colored, os.path.join(output_dir, "model.3mf"))


def main(argv=None):
    args = _parse_args(argv)
    if args.colors < 2:
        sys.exit("--colors must be >= 2")
    if args.colors > 4:
        print("warning: capping colors at 4 (ACE unit limit)", file=sys.stderr)
        args.colors = 4

    os.makedirs(args.output_dir, exist_ok=True)
    arr = _load_scaled_array(args.image, args.max_px)
    h_px, w_px = arr.shape[:2]
    scale = args.width_mm / w_px
    height_mm = h_px * scale

    labels, centers = quantize(arr, args.colors)
    bg = background_color(labels, args.colors)
    footprint = Polygon([(0, 0), (args.width_mm, 0), (args.width_mm, height_mm), (0, height_mm)])

    fg_polys_by_color = {
        k: component_polygons(cleanup_mask(labels == k), scale)
        for k in range(args.colors)
        if k != bg
    }
    bg_poly = _compute_background_poly(footprint, fg_polys_by_color)

    palette = []
    color_meshes = {}
    bg_entry, bg_mesh = _export_color_body(
        args.output_dir, bg, [bg_poly] if not bg_poly.is_empty else [], args, centers, "background"
    )
    palette.append(bg_entry)
    if bg_mesh is not None:
        color_meshes[bg] = bg_mesh

    for k, polys in fg_polys_by_color.items():
        entry, mesh = _export_color_body(args.output_dir, k, polys, args, centers, "foreground")
        palette.append(entry)
        if mesh is not None:
            color_meshes[k] = mesh

    palette.sort(key=lambda x: x["index"])
    _write_colored_3mf(args.output_dir, palette, color_meshes, centers)

    with open(os.path.join(args.output_dir, "palette.json"), "w") as f:
        json.dump(
            {
                "width_mm": args.width_mm,
                "height_mm": height_mm,
                "base_mm": args.base_mm,
                "depth_mm": args.depth_mm,
                "background_index": bg,
                "colors": palette,
            },
            f,
            indent=2,
        )

    print(
        f"wrote {args.colors} color STLs + palette.json to {args.output_dir} "
        f"(background=color_{bg})",
        file=sys.stderr,
    )
    print(os.path.abspath(args.output_dir))


if __name__ == "__main__":
    main()
