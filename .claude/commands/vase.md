---
description: Generate a vase from a profile curve via cad-operator
---

Build a vase from a profile.

1. Ask the user for:
   - Profile source: either a path to an SVG file describing the vase's side silhouette, or a
     hand-described sequence of points/curve (e.g. "starts 40mm wide at the base, narrows to
     25mm at 100mm height, flares back out to 50mm at the 200mm rim")
   - Overall height (mm) — **ask only if the profile source doesn't already specify a top/rim
     height; if the profile description already states a maximum height (e.g. "at the 200mm
     rim"), derive the height from that and don't ask this parameter**. Always ask this if the
     profile is an SVG file path, since the SVG's own units may not map directly to mm.
   - Twist angle — total rotation from base to rim, in degrees — default 0 (no twist) if not
     specified
   - Wall thickness (mm) — default 2mm if not specified (printable without excessive infill,
     strong enough to hold water in a solid or vase-mode print)
   - Optional surface texture (e.g. ribbing, faceting) — default smooth if not specified

2. Compose a design brief with the profile description/path and all parameters as concrete
   values, flagging any defaults used.

3. Add a new entry to `data/projects.json` with this brief, `status: "brief_in_progress"`.

4. Dispatch the cad-operator agent with the finalized brief to build the model in FreeCAD
   (revolve or loft the profile around the vertical axis, apply twist if specified, shell to
   the wall thickness) and export an STL. Update the `data/projects.json` entry with the
   resulting file paths and `status: "ready_to_slice"`.

5. Report back in plain language what was built, the default choices made (and why), and
   where the files live. If the vase is intended to hold liquid, note that print-prep should
   be told this explicitly, since it affects orientation, wall count, and top/bottom layer
   settings. Suggest running print-prep next.
