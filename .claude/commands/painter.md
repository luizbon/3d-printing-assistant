---
description: Convert an image into per-color 3D bodies for multi-color printing via k-means
---

Convert an image into a multi-color flat print: flat color regions quantized to the nearest
filament on hand, each exported as its own STL for the ACE multi-material unit.

1. Read `data/printer-profile.md` fresh for "Materials on hand" (used to count/suggest colors) and
   "Build volume" (default size). Then ask the user for:
   - Path to the source image (must exist locally)
   - Color count — how many distinct colors to quantize to. Default to the number of distinct
     filament colors on hand, capped at 4 (the ACE unit's limit), flagged if defaulted or capped.
   - Output width in mm — default to a printable fraction of the build volume, flagged if used.
     (Height is derived from the image's aspect ratio.)
   - Base thickness in mm — the backing slab under the colored regions — default 2mm, flagged.
   - Region depth in mm — how tall the colored regions rise above the base — default 1.5mm,
     flagged.

2. Run the painter script:
   `models/triposr/venv/bin/python scripts/painter.py <image> --output-dir <dir> --colors <K>
   --width-mm <W> --base-mm <B> --depth-mm <D>`
   It produces one watertight STL per color plus `palette.json` (the k-means color→RGB mapping and
   which color is the background).

3. Map each quantized color in `palette.json` to the nearest filament in "Materials on hand" (by
   RGB distance), and record the color-to-filament mapping in the brief. If a quantized color has
   no close filament, say so and suggest the closest available.

4. Add a new entry to `data/projects.json` with this brief, the per-body STL paths as `stl_file`
   (a list), and `status: "ready_to_slice"`.

5. (Optional) Dispatch the cad-operator agent to save a `.FCStd` combining the bodies as an
   editable source, using the FreeCAD 1.1 API notes in `cad-operator.md`.

6. Report back in plain language: how many colors, the k-means color→filament mapping, the size
   chosen (and why, if defaulted), and where the per-color STLs live. Note the ACE unit prints all
   bodies in one job via color changes, or they can be printed separately and assembled — that
   decision belongs to print-prep, which must be told the color mapping. Suggest print-prep next.
