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
    models/triposr/venv/bin/python scripts/painter.py <image> \
        --output-dir <dir> [--colors K] [--width-mm W] [--base-mm B] [--depth-mm D]

Dependencies (all in the triposr venv): numpy, scipy, scikit-image, shapely,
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
from skimage import measure
from skimage.morphology import closing, disk
from shapely.geometry import LinearRing, Polygon

# Local colored-3MF writer (same repo).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from three_mf import write_3mf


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
    h, w = labels.shape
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


def component_polygons(mask, scale):
    """Each connected component -> one solid polygon (outer contour, no holes)."""
    labeled, n = ndimage.label(mask)
    result = []
    for comp_id in range(1, n + 1):
        comp = (labeled == comp_id).astype(np.uint8)
        contours = measure.find_contours(comp, 0.5)
        best, best_area = None, -1.0
        for c in contours:
            p = _ring_to_polygon(c, scale)
            if p is not None and p.area > best_area:
                best, best_area = p, p.area
        if best is not None:
            result.append(Polygon(best.exterior))
    return [p for p in result if p.is_valid and not p.is_empty]


def extrude_polygons(polygons, base_mm, depth_mm):
    """Extrude polygons (or MultiPolygons) into prisms at z in [base, base+depth]."""
    meshes = []
    for geom in polygons:
        # A difference/union can yield a MultiPolygon or GeometryCollection.
        if geom is None or geom.is_empty:
            continue
        parts = geom.geoms if hasattr(geom, "geoms") else [geom]
        for poly in parts:
            if poly.geom_type != "Polygon" or poly.is_empty:
                continue
            try:
                m = trimesh.creation.extrude_polygon(poly, height=depth_mm)
            except Exception:
                continue
            m.merge_vertices()
            trimesh.repair.fix_normals(m)
            m.apply_translation([0, 0, base_mm])
            meshes.append(m)
    if not meshes:
        return None
    return trimesh.util.concatenate(meshes)


def main():
    ap = argparse.ArgumentParser(description="Image -> per-color 3D bodies")
    ap.add_argument("image", type=str, help="Path to the input image")
    ap.add_argument("--output-dir", type=str, required=True)
    ap.add_argument("--colors", type=int, default=2)
    ap.add_argument("--width-mm", type=float, default=100.0)
    ap.add_argument("--base-mm", type=float, default=2.0)
    ap.add_argument("--depth-mm", type=float, default=1.5)
    ap.add_argument("--max-px", type=int, default=256)
    args = ap.parse_args()

    if args.colors < 2:
        sys.exit("--colors must be >= 2")
    if args.colors > 4:
        print("warning: capping colors at 4 (ACE unit limit)", file=sys.stderr)
        args.colors = 4

    os.makedirs(args.output_dir, exist_ok=True)

    # --- load + downscale --------------------------------------------------
    img = Image.open(args.image).convert("RGB")
    w, h = img.size
    longest = max(w, h)
    if longest > args.max_px:
        ratio = args.max_px / longest
        img = img.resize((max(1, int(w * ratio)), max(1, int(h * ratio))), Image.LANCZOS)
    arr = np.array(img)
    h_px, w_px = arr.shape[:2]

    scale = args.width_mm / w_px  # mm per pixel (square)
    height_mm = h_px * scale

    # --- quantize ----------------------------------------------------------
    labels, centers = quantize(arr, args.colors)

    # --- identify background ----------------------------------------------
    bg = background_color(labels, args.colors)
    footprint = Polygon(
        [(0, 0), (args.width_mm, 0), (args.width_mm, height_mm), (0, height_mm)]
    )

    # --- build each non-background color's regions -------------------------
    fg_polys_by_color = {}
    for k in range(args.colors):
        if k == bg:
            continue
        mask = cleanup_mask(labels == k)
        fg_polys_by_color[k] = component_polygons(mask, scale)

    # Background region = footprint minus the union of all foreground regions.
    fg_union = None
    for k, polys in fg_polys_by_color.items():
        for p in polys:
            fg_union = p if fg_union is None else fg_union.union(p)
    if fg_union is not None:
        bg_poly = footprint.difference(fg_union)
    else:
        bg_poly = footprint

    palette = []
    color_meshes = {}  # index -> trimesh (for the colored 3MF)

    # --- background color -------------------------------------------------
    bg_mesh = extrude_polygons(
        [bg_poly] if not bg_poly.is_empty else [],
        args.base_mm,
        args.depth_mm,
    )
    bg_path = os.path.join(args.output_dir, f"color_{bg:02d}.stl")
    if bg_mesh is not None:
        bg_mesh.export(bg_path)
        color_meshes[bg] = bg_mesh
    palette.append({"index": bg, "rgb": [round(float(c), 1) for c in centers[bg]],
                    "role": "background"})

    # --- foreground colors ------------------------------------------------
    for k in range(args.colors):
        if k == bg:
            continue
        polys = fg_polys_by_color[k]
        mesh = extrude_polygons(polys, args.base_mm, args.depth_mm)
        out_path = os.path.join(args.output_dir, f"color_{k:02d}.stl")
        if mesh is not None:
            mesh.export(out_path)
            color_meshes[k] = mesh
        else:
            print(f"note: color {k} produced no region, skipped", file=sys.stderr)
        palette.append({"index": k, "rgb": [round(float(c), 1) for c in centers[k]],
                        "role": "foreground"})

    # sort palette by index for readability
    palette.sort(key=lambda x: x["index"])

    # --- write a single colored 3MF combining all color meshes -------------
    colored_meshes = []
    for p in palette:
        k = p["index"]
        mesh = color_meshes.get(k)
        if mesh is not None:
            rgb = [int(round(c)) for c in centers[k]]
            colored_meshes.append({"mesh": mesh, "color": rgb})
    if colored_meshes:
        write_3mf(colored_meshes, os.path.join(args.output_dir, "model.3mf"))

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
