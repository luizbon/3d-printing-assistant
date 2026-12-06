---
description: Generate a multi-color inlay name sign (separate bodies per color) via cad-operator
---

Build a multi-color inlay name sign: recessed text pockets in a base plate, plus inlay text
pieces in a contrasting color that press into the pockets.

1. Read `data/printer-profile.md` fresh for the "Nozzle size" field (used for the default inlay
   clearance below) and "Materials on hand" (to suggest which filaments map to which color). If
   the nozzle size is placeholder text or the file doesn't exist, ask the user rather than
   assuming (never invent a data point). Then ask the user for:
   - The text to display
   - Font — default to Forma's built-in sans-serif vector font (`text3d`) if not specified,
     and name which font was used in the final report. If the user requests a custom font that
     cannot be extruded cleanly, say so clearly and fall back to the default rather than guessing.
   - Sign plate dimensions (width x height x thickness in mm) — if not specified, size the plate
     to fit the text plus a margin at least half the text height on every side, and say so
     explicitly in the final report.
   - Colors: the background (plate) color and the text (inlay) color, mapped to filaments on
     hand. Record the color-to-body mapping in the brief; suggest a material from "Materials on
     hand" for each color if the user hasn't picked one.
   - Inlay depth in mm — how deep the recessed pockets go into the plate. Default half the plate
     thickness, or 2mm at the default plate thickness, flagged if used.
   - Clearance — the gap between each inlay letter and its pocket so the letter fits in. Default
     one nozzle diameter (the value read above), printer-derived and flagged as a default — the
     same loose-fit gap `/puzzle` uses, sized so the slicer can cleanly separate the letter from
     its pocket. A tighter press-fit needs a smaller value, but below roughly one nozzle diameter
     the two bodies can fuse during printing.

2. Compose a design brief with all of the above as concrete values, flagging any defaults used,
   and an explicit color-to-body mapping (plate = background color, inlay text = text color).

3. Add a new entry to `data/projects.json` with this brief, `status: "brief_in_progress"`.

4. Dispatch the cad-operator agent with the finalized brief to build the model in Forma:
   - A base plate with the text subtracted from it as recessed pockets (one body — the
     background color).
   - Inlay text pieces, sized to fit the pockets minus the clearance (one body — the text
     color), so they press in.
   - Export each body as its own STL (base plate + inlay text), and save the combined `.forma`
     script as `forma_file`. Record the per-body STL paths in `data/projects.json` as `stl_file`,
     noting which STL is which color.
   - Update the `data/projects.json` entry with `status: "ready_to_slice"`.

5. Report back in plain language what was built, the color-to-STL mapping, the default choices
   made (and why), and where the files live. Note that the sign can be printed as separate prints
   (base in one color, inlay text in another, then pressed/glued in) or as a single multi-material
   print on the ACE unit — that decision belongs to print-prep, which should be told the color
   mapping explicitly. Suggest running print-prep next.
