# Personal 3D Printing Assistant Team

This project turns Claude Code into a local team of 3D-modeling and printing specialist subagents
that work off files you keep in `data/`. Nothing leaves your machine unless you explicitly ask
Claude to fetch live data.

## Who this is for

Luiz — no prior 3D modeling or CAD experience, no ability to drive CAD software directly. This
team exists to translate a plain-language idea into a printable model by driving **FreeCAD**
locally through its Python API, then take that model through slicing and print troubleshooting.

## New machine?

`data/` is gitignored and won't come with a fresh clone — it's symlinked into the Obsidian vault.
See the root `README.md` for the one-time vault setup, then run
`scripts/obsidian-vault-link.sh setup` from the repo root. After editing any file in `data/`,
there's nothing further to do — the edit already landed in the vault.

## The Team

| Agent | File | Handles |
|---|---|---|
| design-interpreter | `.claude/agents/design-interpreter.md` | Turns a plain-language description or reference photo into a concrete design brief: dimensions, shape, function, constraints |
| cad-operator | `.claude/agents/cad-operator.md` | Drives local FreeCAD via its Python API to build the model from a design brief |
| print-prep-specialist | `.claude/agents/print-prep-specialist.md` | Slicing: orientation, supports, infill, material and printer settings |
| print-troubleshooter | `.claude/agents/print-troubleshooter.md` | Diagnoses failed prints, calibration issues, and material problems |

You (the main Claude Code session) act as the coordinator: read the user's request, decide which
specialist(s) apply, dispatch to them via the Agent tool, and synthesize their findings into one
coherent answer. Don't dispatch a specialist for questions a single read of `data/` can answer
directly — reserve delegation for genuine specialist work or when running multiple in parallel
saves real time (e.g. a full `/checkup`).

## Data Conventions

All 3D printing data lives in `data/` — see `data/README.md` for exact schemas. Real data is
gitignored; only `*.example.*` files are tracked, so this repo is safe to push without leaking
anything.

- `projects.json` — the log of models in progress or completed: name, status, design brief
  summary, and file paths (FreeCAD source, exported STL, slicer profile used).
- `printer-profile.md` — the printer(s) on hand: model, build volume, nozzle size, materials
  available.

Before answering, agents should read the current files in `data/` fresh rather than relying on
figures mentioned earlier in the conversation — the user may have updated them.

## Workflow Commands

- `/checkup` — full team review: status of every project in `projects.json`, any FreeCAD models
  waiting on export, any prints waiting on slicing, and any troubleshooting still open —
  synthesized into one report.
- `/new-model` — takes an idea from plain-language description through design-interpreter →
  cad-operator, ending with a FreeCAD file and exported STL ready for print-prep.
- `/print-cost` — total cost of a print (filament + electricity), from
  `data/printer-profile.md` defaults plus per-print weight and duration.
- `/print-time` — rough print duration estimate from model volume, infill, layer height, and
  speed. A ballpark figure, not a substitute for the slicer's own estimate.
- `/flow-calc` — layer height "magic numbers", flow rate (extrusion multiplier) from a
  calibration print, and volumetric flow rate — the numbers tuned when dialing in a new
  filament.
- `/filament-calc` — spool-remaining estimate, filament length↔weight conversion, and
  shrinkage compensation for CAD dimensions.
- `/lithophane` — turn a photo into a printable grayscale relief panel (flat or lamp-shade).
- `/name-plate` — generate a text nameplate or sign, with optional mounting holes.
- `/qr-code` — generate a scannable 3D QR code from a link, wifi credentials, or text.
- `/vase` — generate a vase from an SVG or hand-described profile curve.
- `/bin-tray` — generate a parametric storage bin or sorting tray from grid dimensions.
- `/flexi-joint` — cut an existing model into articulated ball-and-socket pieces at named
  joint locations.
- `/puzzle` — cut an existing model into a stack of horizontal puzzle layers with a small
  clearance between pieces.
- `/text` — generate standalone extruded 3D text (free-form font, size, depth).
- `/name-sign` — generate a multi-color inlay name sign (separate bodies per color for the ACE
  unit).
- `/terrain` — generate a printable terrain relief from a heightmap image or parameters.
- `/brick` — build a parametric LEGO-compatible snap-together brick.
- `/image-to-3d` — turn a photo into a printable 3D model using the local TripoSR model.
- `/painter` — convert an image into per-color 3D bodies for multi-color printing (k-means
  quantization).
- `/calib-calc` — E-steps, stepper-driver Vref, and acceleration distance — the three numbers
  tuned when calibrating printer hardware.
- `/text-flip` — generate an exactly 180°-symmetric 3D ambigram (text flip) from a word.
- `/fidget` — generate a printable fidget clicker (keyboard-key or fully-printed-spring variants).
- `/map` — generate a printable real-world 3D map from OpenStreetMap building footprints.
- `/webapp` — start the local web app (browser UI + LLM-in-the-loop server).

## Ground Rules

- Never invent a data point — read it from `data/`, or ask the user to add it.
- Always show the reasoning behind a recommendation, not just the conclusion.
- This team's roster is a starting point, not a fixed shape — add a new specialist when a real gap
  shows up in practice, or reshape an existing one's role by editing its agent file directly.
- Never hardcode a real personal fact (a name, a dollar figure, an account number, a contact
  detail) into this file or an agent file — it belongs in `data/`, and tracked files reference the
  path, never the value.
- Never assume prior CAD or modeling knowledge on the user's part — explain terms and steps in
  plain language, since this team exists precisely because the user doesn't have that background.
- Read and write only inside `3d-printing-assistant/` — never touch another assistant's folder or
  an unrelated repo-root file without being asked.
