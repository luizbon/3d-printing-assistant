---
description: Generate a parametric storage bin or sorting tray from grid dimensions via cad-operator
---

Build a storage bin or sorting tray.

1. Read `data/printer-profile.md` fresh for the "Nozzle size" field. If it's been filled in with
   a real number, use it below; if it still shows placeholder text or the file doesn't exist yet,
   fall back to 0.4mm and say explicitly in the final report that this is an assumed nozzle size,
   not a measured figure for their printer.

2. Ask the user for:
   - Overall footprint (width x depth in mm), or grid cell size x rows x columns if they
     think in cells rather than an overall footprint — either is fine, convert cells to an
     overall footprint before composing the brief. If cells are provided: width (mm) =
     columns × cell size, depth (mm) = rows × cell size.
   - Bin/wall height (mm)
   - Wall thickness (mm) — default four times the nozzle size read in Step 1 if not specified
     (a common strong-wall multiple for storage parts; that's 1.6mm at the 0.4mm fallback)
   - Optional internal dividers (count and placement, splitting the bin into compartments)
   - Optional label area (a flat recessed or raised strip on the front wall for a written or
     printed label)
   - Floor thickness (mm) — default equal to the wall thickness if not specified

3. Compose a design brief with all of the above as concrete values, flagging any defaults
   used.

4. Add a new entry to `data/projects.json` with this brief, `status: "brief_in_progress"`.

5. Dispatch the cad-operator agent with the finalized brief to build the model in FreeCAD (a
   shelled box with optional divider walls and label area) and export an STL. Update the
   `data/projects.json` entry with the resulting file paths and `status: "ready_to_slice"`.

6. Report back in plain language what was built, the default choices made (and why), and
   where the files live. Suggest running print-prep next.
