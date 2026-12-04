#!/usr/bin/env python3
"""
Generate a printable real-world city-block model from OpenStreetMap data.

Pipeline (deterministic, live-fetch then local):
  1. Geocode a place name (Nominatim) to a bounding box, or accept an explicit
     bbox (south, west, north, east).
  2. Fetch building footprints + tags from Overpass (`out geom`).
  3. Project each footprint with an equirectangular approximation (adequate at
     city-block scale; avoids pyproj/rasterio).
  4. Extrude each building to its height: `height` tag, else `building:levels`*3m,
     else a 10m fallback (the fallback rate is reported).
  5. Scale so the longest edge = target mm, seat on Z=0, export a watertight STL.

This is the generic "real-world map generator" feature; Niterói/Icaraí is one
instance. v1 covers footprints + heights only (terrain/roads/parks deferred).

Usage:
    .venv/bin/python3 scripts/osm_map.py \
        --location "Icaraí, Niterói, Brazil" | --bbox S,W,N,E | --maps-url <url> \
        --output-dir <dir> [--longest-mm L] [--base-mm B] [--water]

Dependencies: requests, shapely, numpy, trimesh, manifold3d (all present).
"""

import argparse
import json
import math
import os
import re
import sys
from urllib.parse import parse_qs, unquote, urlparse

import numpy as np
import requests
import trimesh
from shapely.geometry import Polygon

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from three_mf import write_3mf  # noqa: E402

OVERPLANET = "https://overpass-api.de/api/interpreter"
OVERPLASS_MIRRORS = [
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]
NOMINATIM = "https://nominatim.openstreetmap.org/search"
UA = {"User-Agent": "3d-printing-assistant/1.0 (local CLI)"}

# equirectangular meters-per-degree at the equator
M_PER_DEG_LAT = 110540.0
M_PER_DEG_LON_EQ = 111320.0


def geocode(place):
    r = requests.get(
        NOMINATIM,
        params={"q": place, "format": "json", "limit": 1},
        headers=UA,
        timeout=30,
    )
    r.raise_for_status()
    results = r.json()
    if not results:
        sys.exit(f"no geocode result for {place!r}")
    bb = results[0]["boundingbox"]  # [s, n, w, e] as strings
    s, n, w, e = map(float, bb)
    return s, w, n, e, results[0]["display_name"]


def _zoom_to_extent_m(lat, zoom):
    """Approximate half-width (meters) of the viewport at a given latitude/zoom.

    Uses the Web-Mercator tile math: ground resolution at the equator is
    156543.03392 * cos(lat) / 2^zoom meters per pixel, and a viewport is
    ~a few hundred pixels wide. We return a reasonable half-extent so a
    shared link roughly matches what the user saw.
    """
    if zoom is None:
        zoom = 16
    zoom = max(1, min(zoom, 21))
    m_per_px = 156543.03392 * math.cos(math.radians(lat)) / (2 ** zoom)
    viewport_px = 640.0  # typical embedded-map width
    half_w_m = m_per_px * viewport_px / 2.0
    return half_w_m


def _bbox_from_center(lat, lng, val=16.0, unit="z"):
    if unit == "m":
        half_m = val / 2.0
        label = f"Google Maps @{lat:.5f},{lng:.5f} {val:g}m"
    else:
        half_m = _zoom_to_extent_m(lat, val)
        label = f"Google Maps @{lat:.5f},{lng:.5f} z{val:g}"
    dlat = half_m / M_PER_DEG_LAT
    dlon = half_m / (M_PER_DEG_LON_EQ * math.cos(math.radians(lat)))
    return (lat - dlat, lng - dlon, lat + dlat, lng + dlon, label)


def bbox_from_google_maps(url):
    """Extract (south, west, north, east, label) from a Google Maps URL."""
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)

    at_pat = r"@(-?\d+\.\d+),(-?\d+\.\d+),(\d+(?:\.\d+)?)([zm])"
    if m := re.search(at_pat, unquote(url)):
        return _bbox_from_center(float(m.group(1)), float(m.group(2)), float(m.group(3)), m.group(4))

    if m := re.search(r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)(?:!(\d+(?:\.\d+)?)([zm]))?", url):
        val = float(m.group(3)) if m.group(3) else 16.0
        unit = m.group(4) if m.group(4) else "z"
        return _bbox_from_center(float(m.group(1)), float(m.group(2)), val, unit)

    if "ll" in qs:
        lat, lng = map(float, qs["ll"][0].split(","))
        zoom = float(qs.get("z", ["16"])[0])
        return _bbox_from_center(lat, lng, zoom, "z")

    if "q" in qs:
        return geocode(qs["q"][0])

    if m := re.search(at_pat, unquote(parsed.path)):
        return _bbox_from_center(float(m.group(1)), float(m.group(2)), float(m.group(3)), m.group(4))

    sys.exit(f"could not extract a location from Google Maps URL: {url}")


def fetch_buildings(s, w, n, e):
    query = f'[out:json][timeout:60];(way["building"]({s},{w},{n},{e}););out geom;'
    last_err = None
    for url in OVERPLASS_MIRRORS:
        try:
            r = requests.post(url, data={"data": query}, headers=UA, timeout=90)
            if r.status_code == 200:
                return r.json()
            last_err = f"{url}: HTTP {r.status_code}"
        except Exception as ex:
            last_err = f"{url}: {ex}"
    sys.exit(f"all Overpass mirrors failed ({last_err})")


def building_height(tags):
    """Return (height_m, source) for an OSM building's tags."""
    if "height" in tags:
        try:
            return float(tags["height"]), "height"
        except ValueError:
            pass
    if "building:levels" in tags:
        try:
            return float(tags["building:levels"]) * 3.0, "levels"
        except ValueError:
            pass
    return 10.0, "fallback"


def _parse_args(argv):
    ap = argparse.ArgumentParser(description="OSM -> printable city-block model")
    ap.add_argument("--location", type=str, default=None)
    ap.add_argument("--bbox", type=str, default=None, help="south,west,north,east")
    ap.add_argument("--maps-url", type=str, default=None, help="Google Maps URL")
    ap.add_argument("--output-dir", type=str, required=True)
    ap.add_argument("--longest-mm", type=float, default=120.0)
    ap.add_argument("--base-mm", type=float, default=2.0)
    ap.add_argument("--water", action="store_true")
    return ap.parse_args(argv)


def _resolve_bbox(args):
    if args.bbox:
        s, w, n, e = map(float, args.bbox.split(","))
        return s, w, n, e, f"bbox {s},{w},{n},{e}"
    if args.maps_url:
        return bbox_from_google_maps(args.maps_url)
    if args.location:
        return geocode(args.location)
    sys.exit("provide --location, --bbox, or --maps-url")


def _load_or_fetch_data(output_dir, s, w, n, e):
    cache_path = os.path.join(output_dir, "osm_cache.json")
    if os.path.exists(cache_path):
        with open(cache_path) as f:
            return json.load(f)
    data = fetch_buildings(s, w, n, e)
    with open(cache_path, "w") as f:
        json.dump(data, f)
    return data


def _extrude_way_mesh(geom, height_m, lat0, lon0):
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
    try:
        m = trimesh.creation.extrude_polygon(poly, height=height_m)
        m.merge_vertices()
        trimesh.repair.fix_normals(m)
        return m
    except Exception:
        return None


def _build_building_meshes(data, lat0, lon0):
    meshes = []
    height_sources = {"height": 0, "levels": 0, "fallback": 0}
    for el in data.get("elements", []):
        if el.get("type") != "way":
            continue
        h, source = building_height(el.get("tags", {}))
        height_sources[source] += 1
        m = _extrude_way_mesh(el.get("geometry", []), h, lat0, lon0)
        if m is not None:
            meshes.append(m)
    return meshes, height_sources


def _add_base_and_scale(mesh, base_mm, longest_mm):
    if base_mm > 0:
        bounds = mesh.bounds
        w_m = bounds[1, 0] - bounds[0, 0]
        d_m = bounds[1, 1] - bounds[0, 1]
        base = trimesh.creation.box(extents=[w_m, d_m, base_mm])
        base.apply_translation([
            (bounds[0, 0] + bounds[1, 0]) / 2,
            (bounds[0, 1] + bounds[1, 1]) / 2,
            base_mm / 2,
        ])
        mesh = trimesh.util.concatenate([mesh, base])
    longest = float(max(mesh.extents[0], mesh.extents[1]))
    mesh.apply_scale(longest_mm / longest)
    mesh.apply_translation([-mesh.bounds[0, 0], -mesh.bounds[0, 1], -mesh.bounds[0, 2]])
    return mesh


def main(argv=None):
    args = _parse_args(argv)
    os.makedirs(args.output_dir, exist_ok=True)
    s, w, n, e, display_name = _resolve_bbox(args)
    data = _load_or_fetch_data(args.output_dir, s, w, n, e)

    meshes, height_sources = _build_building_meshes(data, (s + n) / 2.0, (w + e) / 2.0)
    if not meshes:
        sys.exit("no buildings found in this area — try a denser/downtown area or a larger bbox")

    mesh = _add_base_and_scale(trimesh.util.concatenate(meshes), args.base_mm, args.longest_mm)
    out_path = os.path.join(args.output_dir, "map.stl")
    mesh.export(out_path)
    write_3mf([{"mesh": mesh, "color": (180, 180, 185), "name": "PLA"}], os.path.join(args.output_dir, "map.3mf"))

    n_buildings = len(meshes)
    meta = {
        "display_name": display_name,
        "bbox": [s, w, n, e],
        "buildings": n_buildings,
        "height_sources": height_sources,
        "fallback_rate": height_sources["fallback"] / n_buildings if n_buildings else 0,
        "longest_mm": args.longest_mm,
        "watertight": mesh.is_watertight,
    }
    with open(os.path.join(args.output_dir, "meta.json"), "w") as f:
        json.dump(meta, f, indent=2)

    print(
        f"{n_buildings} buildings, fallback rate {meta['fallback_rate']:.0%}, "
        f"watertight={mesh.is_watertight}",
        file=sys.stderr,
    )
    print(out_path)


if __name__ == "__main__":
    main()
