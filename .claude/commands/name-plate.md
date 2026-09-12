---
description: Generate a printable nameplate or sign from text via cad-operator
---

Build a text nameplate or sign.

1. Ask the user for:
   - The text to display
   - Font — default to FreeCAD's standard system sans-serif font if not specified, and name
     which font was used in the final report
   - Plate dimensions (width x height x thickness in mm) — if not specified, size the plate
     to comfortably fit the text at a readable size plus a margin at least half the text
     height on every side, and say so explicitly in the final report
   - Extrusion depth of the text (how far it's raised above the base plate) — default 1.5mm
     if not specified
   - Optional mounting holes: count, diameter, placement (e.g. "two 4mm holes in the top
     corners")
   - Optional border or plate shape (rectangle, rounded rectangle, oval) — default rectangle
     with a 3mm corner radius if not specified

2. Compose a design brief with all of the above as concrete values, flagging any defaults
   used.

3. Add a new entry to `data/projects.json` with this brief, `status: "brief_in_progress"`.

4. Dispatch the cad-operator agent with the finalized brief to build the model in FreeCAD
   (base plate plus extruded text, using FreeCAD's Draft or Part workbench text tools) and
   export an STL. Update the `data/projects.json` entry with the resulting file paths and
   `status: "ready_to_slice"`.

5. Report back in plain language what was built, the default choices made (and why), and
   where the files live. Suggest running print-prep next.
