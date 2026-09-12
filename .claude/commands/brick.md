---
description: Build a parametric LEGO-compatible snap-together brick via cad-operator
---

Build a LEGO-compatible brick: studs on top, socket tubes and walls below.

The LEGO reference dimensions below are fixed (that's what makes the brick LEGO-compatible); the
only printer-derived number is the snap clearance. These reference values are commonly-cited
community measurements (from the LEGO patent and measurement projects), not an official/licensed
spec.

Reference dimensions (fixed):
- Stud pitch: 8.0mm | Stud diameter: 4.8mm | Stud height: 1.7mm
- Brick height: 9.6mm | Plate height: 3.2mm | Wall thickness: 1.2mm
- Socket tube OD: 6.5mm | Socket tube ID: 4.8mm (opened by the clearance below)
- Brick footprint: (studs × 8) − 0.2mm per axis (undersized so neighboring bricks don't bind)

1. Read `data/printer-profile.md` fresh for the "Nozzle size" field (used for the default
   clearance) and "Build volume" (to cap very large grids). If the nozzle size is placeholder
   text or the file doesn't exist, ask the user rather than assuming (never invent a data point).
   Then ask the user for:
   - Stud grid: M×N (columns × rows of studs), or a footprint in mm converted from the 8mm pitch
     — either is fine, convert one to the other.
   - Height: brick (9.6mm) or plate (3.2mm) — default brick, flagged if used.
   - Clearance: the snap gap between stud and socket. Default one nozzle diameter (the value read
     above), printer-derived and flagged — applied to the socket tube inner diameter so the stud
     enters with a gap the printer can actually reproduce.
   - Wall thickness: default 1.2mm (the LEGO reference value — a fixed geometry number, not
     nozzle-derived; say so in the report).

2. Compose a design brief with all of the above as concrete values, flagging any defaults used,
   and separating the fixed reference dimensions from the printer-derived clearance.

3. Add a new entry to `data/projects.json` with this brief, `status: "brief_in_progress"`.

4. Dispatch the cad-operator agent with the finalized brief to build the brick in FreeCAD:
   - Studs on top at 8mm pitch; hollow underside with socket tubes and walls at the reference
     dimensions, socket tubes opened to 4.8mm + clearance.
   - Export an STL. Update the `data/projects.json` entry with the resulting file paths and
     `status: "ready_to_slice"`.

5. Report back in plain language what was built, the dimensions used — separating fixed LEGO
   reference values (and why they're fixed) from the nozzle-derived clearance (and why it's
   printer-scaled) — and where the files live. Say plainly that FDM-printed bricks rarely clutch
   with genuine injection-molded LEGO as well as real bricks do (injection molding holds ~0.02mm
   tolerances; an FDM nozzle holds far worse, and LEGO clutch depends on a ~0.1mm interference),
   so expect a loose or snug fit rather than a true click, and test-fit against a real brick
   first. Suggest running print-prep next.
