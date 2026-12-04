#!/usr/bin/env python3
"""
Split an already-generated OSM map (map.stl + osm_cache.json, from osm_map.py)
into up to 4 per-color STL bodies for an ACE (multi-material) unit.

Reuses the cached Overpass data — no live fetch. Buildings are grouped into
height tiers (since OSM has no per-building "paint color" concept) and each
tier plus the base slab becomes one color body, matching painter.py's
color_NN.stl + palette.json convention.

Usage:
    .venv/bin/python3 scripts/osm_map_colorize.py \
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


def _parse_args(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir", required=True, help="dir with osm_cache.json + meta.json")
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--longest-mm", type=float, default=120.0)
    ap.add_argument("--base-mm", type=float, default=2.0)
    return ap.parse_args(argv)


def _extrude_way(el, lat0, lon0):
    if el.get("type") != "way":
        return None
    geom = el.get("geometry", [])
    if not (geom and isinstance(geom[0], dict) and "lat" in geom[0]):
        return None
    cos_lat = np.cos(np.radians(lat0))
    pts = [
        ((p["lon"] - lon0) * M_PER_DEG_LON_EQ * cos_lat, (p["lat"] - lat0) * M_PER_DEG_LAT)
        for p in geom
    ]
    if len(pts) < 3:
        return None
    poly = Polygon(pts)
    if not (poly.is_valid and poly.area > 0):
        return None
    h = building_height(el.get("tags", {}))
    try:
        m = trimesh.creation.extrude_polygon(poly, height=h)
        m.merge_vertices()
        trimesh.repair.fix_normals(m)
        return tier_for_height(h), m
    except Exception:
        return None


def _collect_tier_bodies(data, bbox):
    s, w, n, e = bbox
    lat0, lon0 = (s + n) / 2.0, (w + e) / 2.0
    tier_meshes = [[] for _ in TIERS]
    for el in data.get("elements", []):
        res = _extrude_way(el, lat0, lon0)
        if res is not None:
            tier_meshes[res[0]].append(res[1])
    return [trimesh.util.concatenate(ms) if ms else None for ms in tier_meshes]


def _make_base_slab(bounds, base_mm):
    base = trimesh.creation.box(
        extents=[bounds[1, 0] - bounds[0, 0], bounds[1, 1] - bounds[0, 1], base_mm]
    )
    base.apply_translation([
        (bounds[0, 0] + bounds[1, 0]) / 2,
        (bounds[0, 1] + bounds[1, 1]) / 2,
        base_mm / 2,
    ])
    return base


def _export_bodies(output_dir, base, tier_bodies, bounds, scale):
    z_offset = -bounds[0, 2]
    xy_min = [bounds[0, 0], bounds[0, 1]]

    def finish(mesh):
        mesh.apply_translation([-xy_min[0], -xy_min[1], z_offset])
        mesh.apply_scale(scale)
        return mesh

    finish(base).export(os.path.join(output_dir, "color_00.stl"))
    palette = [{"index": 0, "rgb": [0.85, 0.85, 0.85], "role": "base_slab"}]
    for i, (label, _, rgb) in enumerate(TIERS):
        body = tier_bodies[i]
        idx = i + 1
        if body is None:
            print(f"note: tier '{label}' had no buildings, skipped", file=sys.stderr)
            continue
        finish(body).export(os.path.join(output_dir, f"color_{idx:02d}.stl"))
        palette.append({"index": idx, "rgb": rgb, "role": label})
    return palette


def main(argv=None):
    args = _parse_args(argv)
    os.makedirs(args.output_dir, exist_ok=True)
    cache_path = os.path.join(args.input_dir, "osm_cache.json")
    meta_path = os.path.join(args.input_dir, "meta.json")
    if not os.path.exists(cache_path):
        sys.exit(f"no osm_cache.json in {args.input_dir} — run osm_map.py first")

    with open(cache_path) as f:
        data = json.load(f)
    meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {}

    tier_bodies = _collect_tier_bodies(data, meta["bbox"])
    all_bodies = [b for b in tier_bodies if b is not None]
    if not all_bodies:
        sys.exit("no buildings found — nothing to colorize")

    combined = trimesh.util.concatenate(all_bodies)
    bounds = combined.bounds
    base = _make_base_slab(bounds, args.base_mm)
    longest = float(max(combined.extents[0], combined.extents[1]))
    palette = _export_bodies(args.output_dir, base, tier_bodies, bounds, args.longest_mm / longest)

    with open(os.path.join(args.output_dir, "palette.json"), "w") as f:
        json.dump(
            {"longest_mm": args.longest_mm, "base_mm": args.base_mm, "colors": palette},
            f,
            indent=2,
        )
    print(f"wrote {len(palette)} color STLs + palette.json to {args.output_dir}", file=sys.stderr)
    print(args.output_dir)


if __name__ == "__main__":
    main()
