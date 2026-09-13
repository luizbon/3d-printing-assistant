---
description: Generate a printable real-world 3D map from OpenStreetMap building footprints
---

Build a real-world city-block model from OpenStreetMap.

1. Ask the user for:
   - Location — a place name (geocoded) or an explicit bbox (south, west, north, east).
   - Model size — longest edge in mm; default a printable fraction of the build volume (read
     `data/printer-profile.md` fresh), flagged if used.
   - Height source — default `height` tag → `building:levels`×3m → 10m fallback, flagged if the
     fallback is used heavily.
   - Base slab — default on, 2mm.
   - Water — include water polygons (coastline/lake) — default off.

2. Add a `data/projects.json` entry with the brief, `status: "brief_in_progress"`.

3. Run:
   `models/triposr/venv/bin/python scripts/osm_map.py --location <name> --output-dir <dir>
   --longest-mm L --base-mm B [--water]`
   It fetches from Overpass (cached locally), extrudes buildings, and writes `map.stl` + `meta.json`.

4. Update the `data/projects.json` entry with the STL path and `status: "ready_to_slice"`.

5. (Optional) Dispatch the cad-operator agent for a `.FCStd` source.

6. Report: the location/extent, building count, height-source fallback rate, scale (and why, if
   defaulted), and where files live. Note it fetched live OSM data (cached), and that OSM is
   community-maintained (gaps/missing heights possible). Suggest print-prep next.
