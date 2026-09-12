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

2. Verify the local environment exists: `models/triposr/venv/bin/python` and the TripoSR weights.
   If missing, say so clearly and point to the setup step rather than guessing.

3. Add a new entry to `data/projects.json` with this brief, `status: "brief_in_progress"`.

4. Run the local inference:
   `models/triposr/venv/bin/python scripts/triposr.py <photo> --output-dir <dir> --device mps`
   This produces a raw mesh (an open, single-sided reconstruction — not yet printable).

5. Dispatch the cad-operator agent with the raw mesh path and the finalized brief to:
   - Scale the mesh to the target physical size.
   - Close/solidify the open bottom and orient for printing per the orientation hint.
   - Export a clean, watertight STL and save a `.FCStd` file.
   Update the `data/projects.json` entry with the resulting paths and `status: "ready_to_slice"`.

6. Report back in plain language what was built, the scale used (and why, if defaulted), what
   cad-operator changed, and where the files live. Say plainly that single-image reconstruction
   infers the back of the object — it is an approximation, not a photogrammetric scan — so
   expect it to look right from the photographed angle and rougher elsewhere. Suggest print-prep
   next.
