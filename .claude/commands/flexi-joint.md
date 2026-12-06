---
description: Cut an existing model into articulated ball-and-socket pieces at named joint locations via cad-operator
---

Turn an existing model into an articulated (posable) print by cutting ball-and-socket joints
into it.

1. Ask the user for:
   - Path to the source STL (must exist locally)
   - The joints to add, named in plain language (e.g. "shoulder", "elbow", "knee") — one ball
     joint per name
   - Ball diameter per joint, in mm. If the user doesn't specify, don't compute a default now
     — cad-operator needs the rendered model (step 2) to judge local cross-section thickness,
     so defer this to step 2 and have cad-operator propose a value there, sized to roughly a
     third of the model's local thickness at that joint, and report it back for confirmation
     before cutting rather than silently picking one.
   - Socket clearance — the gap between ball and socket so the joint moves freely once printed
     — default 0.3mm if not specified (a common FDM snap-fit tolerance), flagged as a default
     if used

2. Dispatch the cad-operator agent with the source STL and the named joint list. Tell it
   explicitly to do the following, since this is a different starting point than a plain
   design brief:
   - Load the STL into Forma (`load("path.stl")` with `--allow-import-dir`) and render a
     4-view preview screenshot via `forma render --view quad`.
   - Read that screenshot itself (it has the Read tool, which handles images) and estimate
     approximate XYZ coordinates for each named joint based on what it sees.
   - State its interpretation back to the user in plain language before cutting anything —
     e.g. "I'm placing 'shoulder' at approximately (x, y, z) based on the render — confirm or
     tell me where to adjust it." Never cut based on a guessed location without this
     confirmation step; a wrong guess ruins the source model.
   - Once confirmed, cut the model at each joint into a ball-ended piece and a matching
     socket-ended piece (boolean split, not just a cutter tool) using the given ball diameter
     and socket clearance, and export each piece as a separate STL. Never overwrite the source
     STL — write every piece to a new path, since a bad cut is unrecoverable once the original
     is gone.
   - Save the Forma script generating all the cut pieces as separate named parts in a single new
     `.forma` file (not overwriting the source STL) — this is the `forma_file` to
     record in `data/projects.json`, alongside the list of per-piece STL paths as `stl_file`.
   - If the source STL can't be loaded, or the render/read step fails, say so clearly rather
     than guess at joint placement blind.

3. Add a new entry to `data/projects.json` referencing the source STL path and the finalized
   joint list as the brief, `status: "brief_in_progress"`, before dispatching cad-operator's
   cutting work in step 2 (so the attempt is logged even if a later step needs a redo). Use the
   source STL's filename (without extension) plus " (articulated)" as the `name` — e.g.
   "robot-arm (articulated)" for a source file `robot-arm.stl` — unless the user already gave
   this project a name.

4. Once cad-operator finishes, update the `data/projects.json` entry with the resulting piece
   file paths and `status: "ready_to_slice"`.

5. Report back in plain language what was cut, the joint coordinates used (and whether the
   user confirmed or adjusted them), the ball diameter and clearance used for each joint (and
   why, for any that were defaulted), and where the files live. Suggest running print-prep
   next — note that each joint piece may need its own orientation decision for the ball and
   socket to print without excessive support.
