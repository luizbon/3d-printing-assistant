#!/usr/bin/env python3
"""
Split an already-generated OSM map (map.stl + osm_cache.json, from osm_map.py)
into up to 4 per-color STL bodies for an ACE (multi-material) unit.

Reuses the cached Overpass data — no live fetch. Buildings are grouped into
height tiers (since OSM has no per-building "paint color" concept) and each
tier plus the base slab becomes one color body, matching painter.py's
color_NN.stl + palette.json convention.

Usage:
    models/triposr/venv/bin/python scripts/osm_map_colorize.py \
        --input-dir <dir with osm_cache.json + meta.json> \
        --output-dir <dir> [--longest-mm L] [--base-mm B]
"""

import argparse
import json
import os
import sys

import numpy as np
import trimesh
from shapely.geometry import Polygon

M_PER_DEG_LAT = 110540.0
M_PER_DEG_LON_EQ = 111320.0

# (label, max_height_m inclusive, rgb) — last tier catches everything above
TIERS = [
    ("fallback_low_rise", 10.0, [0.6, 0.6, 0.6]),
    ("mid_rise", 20.0, [0.75, 0.55, 0.3]),
    ("high_rise", float("inf"), [0.7, 0.15, 0.15]),
]


def building_height(tags):
    if "height" in tags:
        try:
            return float(tags["height"])
        except ValueError:
            pass
    if "building:levels" in tags:
        try:
            return float(tags["building:levels"]) * 3.0
        except ValueError:
            pass
    return 10.0


def tier_for_height(h):
    for idx, (_, max_h, _) in enumerate(TIERS):
        if h <= max_h:
            return idx
    return len(TIERS) - 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir", required=True, help="dir with osm_cache.json + meta.json")
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--longest-mm", type=float, default=120.0)
    ap.add_argument("--base-mm", type=float, default=2.0)
    args = ap.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    cache_path = os.path.join(args.input_dir, "osm_cache.json")
    meta_path = os.path.join(args.input_dir, "meta.json")
    if not os.path.exists(cache_path):
        sys.exit(f"no osm_cache.json in {args.input_dir} — run osm_map.py first")
    data = json.load(open(cache_path))
    meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {}

    s, w, n, e = meta["bbox"]
    lat0 = (s + n) / 2.0
    lon0 = (w + e) / 2.0

    tier_meshes = [[] for _ in TIERS]

    for el in data.get("elements", []):
        if el.get("type") != "way":
            continue
        tags = el.get("tags", {})
        h = building_height(tags)
        tier = tier_for_height(h)
        geom = el.get("geometry", [])
        if not (geom and isinstance(geom[0], dict) and "lat" in geom[0]):
            continue
        pts = []
        for p in geom:
            lon, lat = p["lon"], p["lat"]
            x = (lon - lon0) * M_PER_DEG_LON_EQ * np.cos(np.radians(lat0))
            y = (lat - lat0) * M_PER_DEG_LAT
            pts.append((x, y))
        if len(pts) < 3:
            continue
        poly = Polygon(pts)
        if not (poly.is_valid and poly.area > 0):
            continue
        try:
            m = trimesh.creation.extrude_polygon(poly, height=h)
            m.merge_vertices()
            trimesh.repair.fix_normals(m)
            tier_meshes[tier].append(m)
        except Exception:
            continue

    tier_bodies = [trimesh.util.concatenate(ms) if ms else None for ms in tier_meshes]
    all_bodies = [b for b in tier_bodies if b is not None]
    if not all_bodies:
        sys.exit("no buildings found — nothing to colorize")

    combined = trimesh.util.concatenate(all_bodies)
    bounds = combined.bounds
    base = trimesh.creation.box(extents=[
        bounds[1, 0] - bounds[0, 0], bounds[1, 1] - bounds[0, 1], args.base_mm
    ])
    base.apply_translation([
        (bounds[0, 0] + bounds[1, 0]) / 2,
        (bounds[0, 1] + bounds[1, 1]) / 2,
        args.base_mm / 2,
    ])

    extents = combined.extents
    longest = float(max(extents[0], extents[1]))
    scale = args.longest_mm / longest
    z_offset = -bounds[0, 2]
    xy_min = [bounds[0, 0], bounds[0, 1]]

    def finish(mesh):
        mesh.apply_translation([-xy_min[0], -xy_min[1], z_offset])
        mesh.apply_scale(scale)
        return mesh

    palette = []
    base_path = os.path.join(args.output_dir, "color_00.stl")
    finish(base).export(base_path)
    palette.append({"index": 0, "rgb": [0.85, 0.85, 0.85], "role": "base_slab"})

    for i, (label, _, rgb) in enumerate(TIERS):
        body = tier_bodies[i]
        idx = i + 1
        if body is None:
            print(f"note: tier '{label}' had no buildings, skipped", file=sys.stderr)
            continue
        out_path = os.path.join(args.output_dir, f"color_{idx:02d}.stl")
        finish(body).export(out_path)
        palette.append({"index": idx, "rgb": rgb, "role": label})

    json.dump(
        {"longest_mm": args.longest_mm, "base_mm": args.base_mm, "colors": palette},
        open(os.path.join(args.output_dir, "palette.json"), "w"),
        indent=2,
    )
    print(f"wrote {len(palette)} color STLs + palette.json to {args.output_dir}", file=sys.stderr)
    print(args.output_dir)


if __name__ == "__main__":
    main()
