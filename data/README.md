# Data Files

Real data files are gitignored (see `../.gitignore`). Copy the `.example.` files, strip
`.example`, and fill in your real values.

## projects.json

A log of every model in progress or completed. Each entry:

```json
{
  "name": "Cable clip",
  "status": "in_progress",
  "brief": "Clip to hold a USB-C cable against a desk edge, 20mm wide, snap-fit onto edges up to 15mm thick",
  "freecad_file": "models/cable-clip.FCStd",
  "stl_file": "models/cable-clip.stl",
  "slicer_profile": null,
  "notes": "Waiting on print-prep pass"
}
```

`status` is one of `brief_in_progress`, `modeling`, `ready_to_slice`, `slicing`, `printing`,
`done`, `failed`.

## printer-profile.md

A short prose description of the printer(s) and materials on hand — the `cad-operator`,
`print-prep-specialist`, and `print-troubleshooter` agents all read this fresh before giving
printer-specific advice. See `printer-profile.example.md` for the exact fields:

- **Printer** — make and model.
- **Build volume** — in mm, e.g. "220 x 220 x 250 mm".
- **Nozzle size** — e.g. "0.4mm".
- **Materials on hand** — e.g. "PLA, PETG".
- **Slicer** — whichever you use, e.g. "PrusaSlicer".
- **Notes** — any quirks, calibration status, or known issues worth remembering across sessions.

You don't have to hand-edit the file yourself: copy `printer-profile.example.md` to
`printer-profile.md` (or let `setup.sh` do it for you) and either fill in the values directly, or
just ask Claude Code "help me set up my printer profile" — it'll ask you for each value and write
the file for you.
