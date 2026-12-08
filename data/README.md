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
  "forma_file": "models/cable-clip.forma",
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
- **Nozzle type** — e.g. "Brass", "Hardened steel", "Stainless steel".
- **Materials on hand** — e.g. "PLA, PETG".
- **Slicer** — whichever you use, e.g. "PrusaSlicer".
- **Notes** — any quirks, calibration status, or known issues worth remembering across sessions.

Three ways to set this up:
- **The web UI (recommended if you have more than one printer)** — the printer-profile pill in
  the header manages named profiles in `printer-profiles.json` (see below). Picking one from the
  dropdown activates it, which rewrites this file to match — every agent keeps reading this same
  file either way. The panel's "Look up with AI" field sends your printer's model name or a
  description to whichever agent is currently selected, which researches the specs and pre-fills
  the form fields for you to review and edit — nothing is saved until you click Save profile.
- **Hand-edit it** — copy `printer-profile.example.md` to `printer-profile.md` (or let `setup.sh`
  do it for you) and fill in the values directly.
- **Ask Claude Code** — "help me set up my printer profile" and it'll ask you for each value and
  write the file for you.

## printer-profiles.json

Only created once you add a profile through the web UI's printer-profile settings panel — not
required if you only ever use one printer and hand-edit `printer-profile.md` directly. Holds
every named profile plus which one is active:

```json
{
  "active_id": "ender3",
  "profiles": [
    {
      "id": "ender3",
      "label": "Ender 3",
      "printer": "Creality Ender 3",
      "build_volume": "220 x 220 x 250 mm",
      "nozzle_size": "0.4mm",
      "nozzle_type": "Brass",
      "materials": "PLA, PETG",
      "slicer": "PrusaSlicer",
      "notes": "Bed adhesion needs a glue stick."
    }
  ]
}
```

Activating a profile (from the dropdown, or via `POST /api/printer-profiles/activate`) rewrites
`printer-profile.md` from the active profile's fields — that's still the only file any agent
actually reads.
