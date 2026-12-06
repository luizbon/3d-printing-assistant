---
description: Turn a photo into a printable grayscale relief panel (lithophane) via cad-operator
---

Build a lithophane from a photo.

1. Read `data/printer-profile.md` fresh for the "Nozzle size" field. If it's been filled in with
   a real number, use it below; if it still shows placeholder text or the file doesn't exist yet,
   fall back to 0.4mm and say explicitly in the final report that this is an assumed nozzle size,
   not a measured figure for their printer.

2. Ask the user for:
   - Path to the source photo (must exist locally)
   - Output shape: flat panel or curved lamp-shade
   - Panel/shade dimensions (width x height in mm for a flat panel; diameter x height for a
     lamp-shade)
   - Minimum thickness (thinnest point, brightest pixels) and maximum thickness (thickest
     point, darkest pixels) — if the user doesn't have a preference, default to 0.8mm min /
     3.0mm max (a typical lithophane range for the nozzle size read in Step 1: thin enough to
     pass backlight at the brightest pixels, thick enough to stay print-strong at the darkest)
     and say so explicitly in the final report
   - Resolution: mm per pixel-sample — default 0.5mm/sample if not specified (coarse enough
     to print cleanly on the nozzle size read in Step 1, fine enough to preserve photo detail),
     flagged as a default if used

3. Compose a design brief: "Lithophane from photo at <path>: <shape> panel, <dimensions>mm,
   thickness mapped from <min>mm (brightest pixels) to <max>mm (darkest pixels), sampled at
   <resolution>mm/pixel. Grayscale brightness maps directly to material thickness — thinner
   areas pass more backlight."

4. Add a new entry to `data/projects.json` with this brief, `status: "brief_in_progress"`.

5. Dispatch the cad-operator agent with the finalized brief (including the source photo path)
   to build the model in Forma and export an STL. Tell cad-operator explicitly that this
   brief's starting point is a photo, not a plain-geometry description: it needs to convert
   the photo to a grayscale heightmap itself (e.g. via Python's Pillow library, reading pixel
   brightness and mapping it to per-sample mesh height as a Forma script or STL) before
   generating the final geometry. If Pillow isn't available in the local Python environment,
   cad-operator should say so clearly rather than guess at a workaround — matching its own stated
   practice for missing Forma. Update the `data/projects.json` entry with the resulting file paths
   and `status: "ready_to_slice"`.

6. Report back in plain language what was built, the thickness/resolution choices made (and
   why, for any that were defaulted rather than specified by the user), and where the files
   live. Suggest running print-prep next.
