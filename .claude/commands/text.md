---
description: Generate standalone extruded 3D text (free-form, single color) via cad-operator
---

Build free-form extruded 3D text.

1. Ask the user for:
   - The text to display
   - Font — default to Forma's built-in sans-serif vector font (`text3d`) if not specified,
     and name which font was used in the final report. If the user requests a custom font, extrude
     its glyph outlines via Python into `extrude2d` or fall back clearly rather than guessing.
   - Text height (cap height) in mm — the height of a capital letter — default 20mm if not
     specified, flagged as a default.
   - Extrusion depth in mm — how far the text is raised/stands out — default 3mm if not
     specified.
   - Optional backing plate — a thin slab behind the letters so they stay one connected piece
     rather than separate letters. Default off. If on, default plate thickness 2mm and a margin
     at least half the text height on every side.

2. Compose a design brief with all of the above as concrete values, flagging any defaults used.

3. Add a new entry to `data/projects.json` with this brief, `status: "brief_in_progress"`.

4. Dispatch the cad-operator agent with the finalized brief to build the model in Forma
   (extrude the text with `text3d("TEXT", height=..., depth=...)` or font-outline `extrude2d`,
   optionally onto a backing plate)
   and export an STL. Update the `data/projects.json` entry with the resulting file paths and
   `status: "ready_to_slice"`.

5. Report back in plain language what was built, the default choices made (and why), and where
   the files live. Suggest running print-prep next.

Note: this command is distinct from `/name-plate`, which builds a badge/plate with optional
mounting holes and plate-first sizing. This command is free-form text where text size is primary
and any plate is just a backing to keep letters connected.
