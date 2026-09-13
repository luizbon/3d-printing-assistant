---
description: Turn a photo into a printable 3D model using the local TripoSR model
---

Turn a photo into a printable 3D model — locally, so the image never leaves your machine.

1. Read `data/printer-profile.md` fresh for the "Build volume" field (used for the default scale).
   Then ask the user for:
   - Path to the source photo (must exist locally)
   - Target physical size — one bounding dimension (height, width, or depth) in mm, or a uniform
     scale factor. Default: fit the longest axis to a printable fraction of the build volume, and
     say so.
   - Output orientation hint (optional) — "standing figure", "relief/plaque", or "flat object" —
     default standing, flagged if used.
   - Marching-cubes resolution — default 256 (TripoSR's default, a good quality/VRAM balance),
     flagged if used.

   ROUTING: if the user's goal is a *flat multi-color* print from an image that carries deep
   colour (a logo, badge, artwork, sign), STOP and use `/painter` instead — that is the
   image→per-color-bodies tool. `/image-to-3d` is for *volumetric* single-color reconstruction
   (figurines, mugs, shoes), not for color-bearing artwork.

2. Verify the local environment exists: `models/triposr/venv/bin/python` and the TripoSR weights.
   If missing, say so clearly and point to the setup step rather than guessing.

3. Add a new entry to `data/projects.json` with this brief, `status: "brief_in_progress"`.

4. Run the local inference:
   `models/triposr/venv/bin/python scripts/triposr.py <photo> --output-dir <dir> --device mps`
   This produces a raw mesh (an open, single-sided reconstruction — not yet printable).

5. Repair + scale + orient the raw mesh into a watertight STL — do NOT use FreeCAD's Part
   workbench for this step (its mesh→shape→mesh round-trip silently drops TripoSR's degenerate
   faces, leaving the STL non-watertight; see `scripts/repair_mesh.py`'s docstring):
   `models/triposr/venv/bin/python scripts/repair_mesh.py <raw mesh> --output <out.stl>
   --target-longest <mm> --orientation <flat|standing|relief>`

6. Simplify the repaired mesh to a print-friendly density (TripoSR output is ~10× denser than
   a 0.4mm nozzle can reproduce; simplification cuts ~80% of faces with no visible detail loss):
   `models/triposr/venv/bin/python scripts/simplify_mesh.py <repaired stl> --output <final.stl>
   --max-deviation-mm 0.2`
   Then dispatch the cad-operator agent to save a `.FCStd` (using `Part.Shape().makeShapeFromMesh
   (mesh.Topology, tol)` and `transformShape` — see the FreeCAD 1.1 API notes in
   `cad-operator.md`) as the editable source, with the simplified STL as the printable output.
   Also emit a colored 3MF (single material, default PLA):
   `models/triposr/venv/bin/python scripts/three_mf.py <final>.3mf --stl <final.stl> --material PLA`.
   Update the `data/projects.json` entry with the resulting paths and `status: "ready_to_slice"`.

7. Report back in plain language what was built, the scale used (and why, if defaulted), what
   was changed (repair + simplification), and where the files live. Say plainly that single-image
   reconstruction infers the back of the object — it is an approximation, not a photogrammetric
   scan — so expect it to look right from the photographed angle and rougher elsewhere. Then give
   the quality expectation: single-image→3D works well for objects with real 3D volume (figurines,
   mugs, shoes, toys) photographed at a 3/4 angle (front + some side), and produces flat,
   low-quality blobs for wide/flat objects (signs, thin shapes) or dead-on photos. If the
   source looks wide/flat, say so BEFORE running and recommend a 3/4-view photo or a more
   volumetric subject instead. Suggest print-prep next.
