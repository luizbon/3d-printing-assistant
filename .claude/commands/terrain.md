---
description: Generate a printable terrain relief from a heightmap image or parameters via cad-operator
---

Build a printable terrain relief: a rectangular solid whose top surface follows a heightmap and
whose base is a flat, print-stable slab.

1. Read `data/printer-profile.md` fresh for the "Build volume" field (used for the default
   footprint and fit cap below). Then ask the user for:
   - Heightmap source: either a path to a grayscale heightmap image (must exist locally), or
     numeric parameters — a grid X/Y size plus a terrain description in plain language (e.g. "a
     ridge running north-south, a basin in the southeast, a peak in the corner"). If a
     description is given, cad-operator generates the heightmap procedurally from it in step 4.
   - Physical size — overall footprint in mm (width x depth). Default to the build volume's
     footprint if not specified, capped to fit the build plate, and say so.
   - Height scale — either a maximum relief height in mm, or a vertical exaggeration factor
     (relief height as a multiple of the footprint's shorter side). Default height = 25% of the
     shorter footprint side, flagged as a default.
   - Base thickness in mm — the flat slab under the lowest point of the terrain. Default 2mm,
     flagged if used.
   - Grid resolution — samples per axis, or mm per sample. Default 0.5mm/sample (the same
     resolution default `/lithophane` uses, fine enough for relief detail and clean on a 0.4mm
     nozzle), flagged if used.

2. Compose a design brief with all of the above as concrete values, flagging any defaults used.

3. Add a new entry to `data/projects.json` with this brief, `status: "brief_in_progress"`.

4. Dispatch the cad-operator agent with the finalized brief to build the model:
   - Convert the heightmap to a per-sample height grid: read pixel brightness from the image, or
     generate the grid procedurally from the description (if the source is a description rather
     than an image).
   - Build a rectangular relief solid whose top surface follows that height grid, scaled to the
     physical size and height scale, sitting on a flat base slab of the given thickness.
   - Export an STL. Update the `data/projects.json` entry with the resulting file paths and
     `status: "ready_to_slice"`.
   - If the heightmap image can't be read (or Pillow isn't available locally), say so clearly
     rather than guess at the height data — matching cad-operator's stated practice for missing
     tooling.

5. Report back in plain language what was built, the default choices made (and why), and where
   the files live. Suggest running print-prep next — note that a terrain relief prints best
   face-up with the base down, and the 25%-height default keeps overhangs shallow enough to
   usually avoid supports.
