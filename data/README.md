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

A short prose description of the printer(s) and materials on hand — model, build volume, nozzle
size, materials available (e.g. "PLA, PETG"), and anything the print-prep-specialist and
print-troubleshooter need to know to give printer-specific advice.

Three additional fields support the `/print-cost` calculator:
- **Filament cost** — price per kg, e.g. "R$120/kg, all materials" (or broken out per material
  if prices differ).
- **Electricity rate** — local price per kWh, e.g. "R$0.95/kWh".
- **Printer power draw** — approximate wattage while printing, e.g. "150W". Optional — if
  blank, `/print-cost` uses a documented ~150W average FDM-printer assumption and says so.

Leave any of the three as the placeholder text shown in `printer-profile.example.md` until you
have a real figure; `/print-cost` will ask for the value directly instead of guessing.
