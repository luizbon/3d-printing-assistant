---
description: Cut an existing model into a stack of horizontal puzzle layers via cad-operator
---

Turn an existing model into a stacking puzzle by cutting it into horizontal layers.

1. Read `data/printer-profile.md` fresh for the "Nozzle size" field (used for the default
   clearance below). If it's placeholder text or the file doesn't exist yet, ask the user for
   their nozzle size rather than assuming (never invent a data point). Then ask the user for:
   - Path to the source STL (must exist locally)
   - Slice count (number of layers, 2 or more) OR a target layer thickness in mm — either is
     fine; the command converts one to the other from the model's bounding-box height, which
     cad-operator reads in step 3. If the user gives neither, default to 5 layers and say so
     explicitly in the final report.
   - Clearance — the total gap between adjacent pieces, split evenly across each cut plane.
     Default to one nozzle diameter (the value read above) if not specified — a loose-fit gap
     that scales with the printer's actual resolution (0.4mm at the stock 0.4mm nozzle), flagged
     as a derived default in the final report. If the user gives their own value, theirs wins.
   - Alignment aid (optional, default off) — a centered cylindrical peg-and-hole per seam to
     stop layers from sliding sideways. Off by default to keep this a plain boolean cut.

2. Add a new entry to `data/projects.json` referencing the source STL path and the finalized cut
   parameters as the brief, `status: "brief_in_progress"`, BEFORE dispatching the cutting work in
   step 3 (so the attempt is logged even if a later step needs a redo). Use the source STL's
   filename (without extension) plus " (puzzle)" as the `name` — e.g. "bust (puzzle)" for a
   source file `bust.stl` — unless the user already gave this project a name.

3. Dispatch the cad-operator agent with the source STL and the cut parameters. Tell it explicitly
   to do the following, since this is a mesh/boolean starting point rather than a plain design
   brief:
   - Load the STL into Forma (`load("path.stl")` with `--allow-import-dir`) and read the
     model's bounding-box height from `sculta eval --unit mm --json` (or `forma eval`).
   - Compute the slice planes: if the user gave a slice count, divide the bounding-box height
     evenly into that many layers; if the user gave a target layer thickness, the slice count is
     the bounding-box height divided by that thickness (round to the nearest whole layer).
   - Cut the mesh along horizontal planes with Forma booleans / `bisect`, leaving a gap of
     `clearance / 2` between each adjacent piece (so the total gap between two assembled pieces
     equals the chosen clearance).
   - If the alignment aid was requested, add one centered peg-and-hole per seam: a peg of
     diameter roughly a third of the layer's smaller XY dimension, half its height on the lower
     piece and the matching hole on the upper piece, centered on the layer's XY bounding-box
     center.
   - Export each piece as a separate STL, writing every piece to a new path. Never overwrite the
     source STL — a bad cut is unrecoverable once the original is gone.
   - Save the Forma script generating all cut pieces as separate named parts in a single new
     `.forma` file (not overwriting the original source file) — this is the `forma_file` to record in
     `data/projects.json`, alongside the list of per-piece STL paths as `stl_file`.
   - If the source STL can't be loaded, or the bounding-box read fails, say so clearly rather
     than guess at cut placement blind.

4. Update the `data/projects.json` entry with the resulting piece file paths and
   `status: "ready_to_slice"`.

5. Report back in plain language: the piece count, the slice thickness used, the clearance used
   (and why, if derived from the nozzle size), whether an alignment aid was added (and its peg
   diameter if so), and where the files live. Suggest running print-prep next — note that each
   piece may need its own orientation decision (top and bottom layers of the stack print
   face-down; interior layers are flat both sides).
