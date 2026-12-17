# 3D Printing Assistant

Turns Claude Code (or any AI coding CLI that reads `AGENTS.md` / `CLAUDE.md`, such as Antigravity `agy`, `pi`, or Cursor) into a local team of 3D-modelling and printing specialist agents. Describe what you need in plain language — or share caliper measurements, reference photos, or slicer project `.3mf` files — and the team designs the parametric model in **Forma**, verifies printability and clearances, packages slicer-ready `.3mf` files, and helps troubleshoot physical prints.

Nothing leaves your machine unless you explicitly ask for live data (for example, an OpenStreetMap lookup via `/map`).

## Ways of Working

```text
Plain-language idea / caliper measurements / photo
  │
  ▼  design-interpreter
Design brief (dimensions, tolerances, constraints)
  │
  ▼  cad-operator  ──▶  models/<name>.forma + models/<name>.stl
Parametric Forma-Pipe CAD + clearance() + strict watertight mesh checks
  │
  ├─▶  scripts.print_check  ──▶  .preview.png + .heatmap.png + report
  │    4-view studio renders + DFM checks tailored to data/printer-profile.md
  │
  ├─▶  scripts/three_mf.py  ──▶  models/<name>.3mf
  │    Native slicer project archive with printer/nozzle type, project process
  │    overrides, per-filament arrays, and Brass + Hardened Steel nozzle options
  │
  ▼  print-prep-specialist / print-troubleshooter
Slicer profile tuning, test-fit iteration, and photo/3MF failure diagnosis
```

1. **Describe or iterate in plain language:** Your AI session acts as coordinator across four specialists defined in [`.claude/agents/`](.claude/agents/) (`design-interpreter`, `cad-operator`, `print-prep-specialist`, `print-troubleshooter`) plus the workflow commands listed in [`AGENTS.md`](AGENTS.md).
2. **Parametric CAD & strict mesh checks (`Sculta` / `Forma`):** `cad-operator` authors parametric scripts in `models/<name>.forma` with explicit `clearance()` checks between moving or fitting parts, and exports strict watertight STLs (`sculta eval --strict --critique`). Multi-part assemblies export together via `--scene` as well as per-part STLs.
3. **Automated DFM checks & renders:** After every STL export, run `.venv/bin/python3 -m scripts.print_check <stl>` (passing `--material PETG` etc. when overriding your default). It invokes `sculta render` and `sculta-print check` (with fallback to legacy `forma` / `forma-print`) against `data/printer-profile.md`, producing `<stem>.preview.png`, `<stem>.heatmap.png`, and a plain-language printability report.
4. **Self-contained `.3mf` project packaging:** Run `.venv/bin/python3 scripts/three_mf.py` (backed by `scripts/slicer_settings.py`) to package one or more STLs into a BambuStudio / Anycubic Slicer Next-compatible `.3mf` archive. Every exported `.3mf` embeds:
   - Your printer, build volume, nozzle diameter, and **nozzle type** (`brass` vs `hardened_steel`) from `data/printer-profile.md` (matching local Anycubic Slicer Next presets when present).
   - Project-specific process settings (`--process-settings`, tracked via `different_settings_to_system`).
   - Per-filament settings for every slot in both single-filament and multi-filament projects (colour, density, flow ratio, volumetric cap, bed temp, fans, pressure advance, retraction, flush matrix).
   - Both **Brass (`_BRASS`)** and **Hardened Steel (`_HS`)** nozzle temperature and fan options on every filament slot.
5. **Real-world calibration & troubleshooting loop:** Feed caliper measurements, photos of printed parts, or saved slicer `.3mf` files back into the conversation — the team tightens tolerances directly in the `.forma` parameters or diagnoses extruder/slicer mismatches from the embedded project settings.

## Requirements

- **Python 3.9+**
- **Rust (`cargo`) + [`just`](https://just.systems/)** — builds and installs the pinned Sculta/Forma fork (`sculta` for headless 3D modelling and studio preview PNGs, plus `sculta-print` for automated print-readiness checks). See [`docs/forma.md`](docs/forma.md).
- **A local AI coding CLI** on your `PATH` that reads `AGENTS.md` / `CLAUDE.md` (e.g. [Claude Code](https://claude.com/claude-code), `agy`, `pi`, or `cursor-agent`).

## Quickstart

```bash
git clone <this repo>
cd 3d-printing-assistant
./setup.sh
```

`setup.sh` creates `.venv/`, installs Python dependencies from `requirements.txt`, checks or installs the pinned Forma binaries into `.tools/forma/bin/`, detects installed AI CLIs, and creates your gitignored `data/` files from `data/*.example.*`.

1. **Set up your printer profile:** Edit `data/printer-profile.md` directly (see [`data/README.md`](data/README.md) for all fields: `Printer`, `Build volume`, `Nozzle size`, `Nozzle type`, `Materials on hand`, `Slicer`, `Notes`), or ask your AI agent to set it up for you. `data/projects.json` is maintained automatically as you work through models.
2. **Start designing:** Open the repository in Claude Code (or your preferred AI CLI) and run `/new-model`, `/bin-tray`, `/lithophane`, `/painter`, or any command in [`AGENTS.md`](AGENTS.md).
3. **Standalone script utilities:**
   - Check print readiness & render previews: `.venv/bin/python3 -m scripts.print_check models/<name>.stl`
   - Package STLs into a `.3mf` with embedded slicer/filament/nozzle settings:
     `.venv/bin/python3 scripts/three_mf.py models/<name>.3mf --stl models/<name>.stl --material PETG`

## Development & Quality Checks

Run tests and code-quality checks via `just`:

- `just preflight` — runs `ruff` linting, the `pytest` suite, and enforces `CRAP <= 30` across all functions in `scripts/`.
- `just mutation` — runs `mutmut` mutation testing against `scripts/print_check/` and fails if any mutant survives.
- `just forma-install` / `just forma-dev` / `just forma-test` / `just forma-fetch` — manages, builds, tests, and syncs upstream `wrong-nebula/forma` into our pinned Forma fork (`docs/forma.md`).

For repo-modifying changes, isolate work in a git worktree under `.worktrees/` before merging cleanly into `main`.

## Windows

Run `setup.sh` and the workflow under WSL — the same environment Claude Code typically uses on Windows.

## Licence

MIT — see `LICENSE`.
