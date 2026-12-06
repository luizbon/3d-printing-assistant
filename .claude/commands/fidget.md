---
description: Generate a printable fidget clicker — keyboard-key or fully-printed-spring variants
---

Build a fidget clicker. Ask which variant, then collect parameters:

1. Variant (required):
   - `--keyboard` — a real Cherry-MX keycap on a printed housing + stem + leaf detent.
   - `--printed` — fully 3D-printed (button + printed leaf-spring detent, no external parts).
2. Read `data/printer-profile.md` fresh for "Nozzle size" (clearance) and "Materials on hand"
   (suggest the spring/button material). Then ask for:
   - Body size (width × height × depth mm) — default ~45×30×15, flagged.
   - Clearance — default one nozzle diameter, nozzle-derived, flagged.
   - Wall thickness — default 2mm, flagged.
   - (keyboard variant only) printed keycap or real keycap — default real, flagged.

3. Run:
   `.venv/bin/python3 scripts/fidget.py --variant <variant> --output-dir <dir>
   --width-mm W --height-mm H --depth-mm D --clearance-mm C --wall-mm T`
   It emits per-part STLs + `parts.json`.

4. Add a `data/projects.json` entry with the brief, per-part STL paths as `stl_file` (list), and
   `status: "ready_to_slice"`.

5. (Optional) Dispatch the cad-operator agent to wrap the parts in a `.forma` scene source.

6. Report: the variant, per-part STL paths, the clearance (and why, if defaulted), and the honest
   assembly/feel notes — test-fit the keycap stem against the real keycap; the printed-spring
   click feel varies with material (PLA/PETG crisp, TPU soft). Suggest print-prep next.
