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
    models/triposr/venv/bin/python scripts/osm_map.py \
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
import time
from urllib.parse import parse_qs, unquote, urlparse

import numpy as np
import requests
import trimesh
from shapely.geometry import Polygon, shape
from shapely.ops import unary_union

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from three_mf import write_3mf, MATERIAL_COLORS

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


def bbox_from_google_maps(url):
    """Extract (south, west, north, east, label) from a Google Maps URL.

    Supports the common forms:
      - https://www.google.com/maps/@-22.907,-43.126,16z       (center + zoom)
      - https://maps.google.com/?q=-22.907,-43.126              (search)
      - https://www.google.com/maps/place/.../@lat,lng,15z      (place)
      - https://www.google.com/maps?ll=lat,lng&z=16             (query params)
      - long URLs with !3d<lat>!4d<lng>!<zoom>z
    """
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)

    # 1. @lat,lng,ZOOMz or @lat,lng,ALTITUDEm form (most common for shared links)
    m = re.search(r"@(-?\d+\.\d+),(-?\d+\.\d+),(\d+(?:\.\d+)?)([zm])", unquote(url))
    if m:
        lat, lng, val, unit = float(m.group(1)), float(m.group(2)), float(m.group(3)), m.group(4)
        if unit == "m":
            half_m = val / 2.0
            label = f"Google Maps @{lat:.5f},{lng:.5f} {val:g}m"
        else:
            half_m = _zoom_to_extent_m(lat, val)
            label = f"Google Maps @{lat:.5f},{lng:.5f} z{val:g}"
        dlat = half_m / M_PER_DEG_LAT
        dlon = half_m / (M_PER_DEG_LON_EQ * math.cos(math.radians(lat)))
        return (lat - dlat, lng - dlon, lat + dlat, lng + dlon, label)

    # 2. !3d<lat>!4d<lng> (and optional !<zoom>z or !<alt>m) form
    m = re.search(r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)(?:!(\d+(?:\.\d+)?)([zm]))?", url)
    if m:
        lat, lng = float(m.group(1)), float(m.group(2))
        val = float(m.group(3)) if m.group(3) else 16.0
        unit = m.group(4) if m.group(4) else "z"
        if unit == "m":
            half_m = val / 2.0
            label = f"Google Maps @{lat:.5f},{lng:.5f} {val:g}m"
        else:
            half_m = _zoom_to_extent_m(lat, val)
            label = f"Google Maps @{lat:.5f},{lng:.5f} z{val:g}"
        dlat = half_m / M_PER_DEG_LAT
        dlon = half_m / (M_PER_DEG_LON_EQ * math.cos(math.radians(lat)))
        return (lat - dlat, lng - dlon, lat + dlat, lng + dlon, label)

    # 3. ?ll=lat,lng&z=zoom
    if "ll" in qs:
        lat, lng = map(float, qs["ll"][0].split(","))
        zoom = float(qs.get("z", ["16"])[0])
        half_m = _zoom_to_extent_m(lat, zoom)
        dlat = half_m / M_PER_DEG_LAT
        dlon = half_m / (M_PER_DEG_LON_EQ * math.cos(math.radians(lat)))
        return (lat - dlat, lng - dlon, lat + dlat, lng + dlon,
                f"Google Maps @{lat:.5f},{lng:.5f} z{zoom:g}")

    # 4. ?q=... search — geocode it
    if "q" in qs:
        query = qs["q"][0]
        return geocode(query)

    # 5. place URL: last @lat,lng,z or @lat,lng,m in the path
    m = re.search(r"@(-?\d+\.\d+),(-?\d+\.\d+),(\d+(?:\.\d+)?)([zm])", unquote(parsed.path))
    if m:
        lat, lng, val, unit = float(m.group(1)), float(m.group(2)), float(m.group(3)), m.group(4)
        if unit == "m":
            half_m = val / 2.0
            label = f"Google Maps @{lat:.5f},{lng:.5f} {val:g}m"
        else:
            half_m = _zoom_to_extent_m(lat, val)
            label = f"Google Maps @{lat:.5f},{lng:.5f} z{val:g}"
        dlat = half_m / M_PER_DEG_LAT
        dlon = half_m / (M_PER_DEG_LON_EQ * math.cos(math.radians(lat)))
        return (lat - dlat, lng - dlon, lat + dlat, lng + dlon, label)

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


def main():
    ap = argparse.ArgumentParser(description="OSM -> printable city-block model")
    ap.add_argument("--location", type=str, default=None)
    ap.add_argument("--bbox", type=str, default=None, help="south,west,north,east")
    ap.add_argument("--maps-url", type=str, default=None, help="Google Maps URL")
    ap.add_argument("--output-dir", type=str, required=True)
    ap.add_argument("--longest-mm", type=float, default=120.0)
    ap.add_argument("--base-mm", type=float, default=2.0)
    ap.add_argument("--water", action="store_true")
    args = ap.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    # --- resolve bbox ------------------------------------------------------
    if args.bbox:
        s, w, n, e = map(float, args.bbox.split(","))
        display_name = f"bbox {s},{w},{n},{e}"
    elif args.maps_url:
        s, w, n, e, display_name = bbox_from_google_maps(args.maps_url)
    elif args.location:
        s, w, n, e, display_name = geocode(args.location)
    else:
        sys.exit("provide --location, --bbox, or --maps-url")

    lat0 = (s + n) / 2.0
    lon0 = (w + e) / 2.0

    # --- fetch (cached) ----------------------------------------------------
    cache_path = os.path.join(args.output_dir, "osm_cache.json")
    if os.path.exists(cache_path):
        data = json.load(open(cache_path))
    else:
        data = fetch_buildings(s, w, n, e)
        json.dump(data, open(cache_path, "w"))

    # --- extract building polygons + heights -------------------------------
    def project(geom):
        # geom is a GeoJSON-ish dict with 'coordinates'
        polys = []
        coords = geom.get("coordinates", [])
        if geom.get("type") == "Polygon":
            coords = [coords]
        for ring in coords:
            pts = []
            for lon, lat in ring:
                x = (lon - lon0) * M_PER_DEG_LON_EQ * np.cos(np.radians(lat0))
                y = (lat - lat0) * M_PER_DEG_LAT
                pts.append((x, y))
            if len(pts) >= 3:
                p = Polygon(pts)
                if p.is_valid and p.area > 0:
                    polys.append(p)
        return polys

    meshes = []
    n_buildings = 0
    fallbacks = 0
    height_sources = {"height": 0, "levels": 0, "fallback": 0}

    for el in data.get("elements", []):
        if el.get("type") != "way":
            continue
        tags = el.get("tags", {})
        h, source = building_height(tags)
        height_sources[source] += 1
        if source == "fallback":
            fallbacks += 1
        geom = el.get("geometry", [])
        # Overpass 'out geom' gives geometry as a list of {lat, lon} for ways,
        # or GeoJSON-style. Handle the common list-of-points form.
        if geom and isinstance(geom[0], dict) and "lat" in geom[0]:
            pts = []
            for p in geom:
                lon, lat = p["lon"], p["lat"]
                x = (lon - lon0) * M_PER_DEG_LON_EQ * np.cos(np.radians(lat0))
                y = (lat - lat0) * M_PER_DEG_LAT
                pts.append((x, y))
            if len(pts) >= 3:
                poly = Polygon(pts)
                if poly.is_valid and poly.area > 0:
                    try:
                        m = trimesh.creation.extrude_polygon(poly, height=h)
                        m.merge_vertices()
                        trimesh.repair.fix_normals(m)
                        meshes.append(m)
                        n_buildings += 1
                    except Exception:
                        continue

    if not meshes:
        sys.exit("no buildings found in this area — try a denser/downtown area or a larger bbox")

    mesh = trimesh.util.concatenate(meshes)

    # --- optional base slab + water ---------------------------------------
    if args.base_mm > 0 or args.water:
        # compute footprint bounds of all buildings
        bounds = mesh.bounds
        w_m = bounds[1, 0] - bounds[0, 0]
        d_m = bounds[1, 1] - bounds[0, 1]
        if args.base_mm > 0:
            base = trimesh.creation.box(extents=[w_m, d_m, args.base_mm])
            base.apply_translation([
                (bounds[0, 0] + bounds[1, 0]) / 2,
                (bounds[0, 1] + bounds[1, 1]) / 2,
                args.base_mm / 2,
            ])
            mesh = trimesh.util.concatenate([mesh, base])

    # --- scale to target longest edge -------------------------------------
    extents = mesh.extents
    longest = float(max(extents[0], extents[1]))
    scale = args.longest_mm / longest
    mesh.apply_scale(scale)
    # seat on Z=0
    mesh.apply_translation([-mesh.bounds[0, 0], -mesh.bounds[0, 1], -mesh.bounds[0, 2]])

    out_path = os.path.join(args.output_dir, "map.stl")
    mesh.export(out_path)
    # Colored 3MF (single material: default PLA + a neutral grey preview).
    write_3mf(
        [{"mesh": mesh, "color": (180, 180, 185), "name": "PLA"}],
        os.path.join(args.output_dir, "map.3mf"),
    )

    meta = {
        "display_name": display_name,
        "bbox": [s, w, n, e],
        "buildings": n_buildings,
        "height_sources": height_sources,
        "fallback_rate": fallbacks / n_buildings if n_buildings else 0,
        "longest_mm": args.longest_mm,
        "watertight": mesh.is_watertight,
    }
    json.dump(meta, open(os.path.join(args.output_dir, "meta.json"), "w"), indent=2)

    print(f"{n_buildings} buildings, fallback rate {meta['fallback_rate']:.0%}, "
          f"watertight={mesh.is_watertight}", file=sys.stderr)
    print(out_path)


if __name__ == "__main__":
    main()
