# 3D Printing Assistant

Turns Claude Code (or any supported local AI CLI, or your own API key) into a local team of 3D
modeling and printing specialist subagents, plus a web UI for driving them without a terminal.
Describe an idea in plain language, and it builds a FreeCAD model, exports a printable STL, and
walks you through slicing and print troubleshooting. See `AGENTS.md` for the team roster, data
conventions, and the full workflow-command list. (`CLAUDE.md` is a symlink to `AGENTS.md`, kept
so Claude Code finds it under either name.)

Nothing leaves your machine unless you explicitly ask it to fetch live data (e.g. a map lookup).

## Requirements

- **Python 3.9+**
- **[FreeCAD](https://www.freecad.org/downloads.php)** — drives all 3D modeling. Tested against
  1.1.x.
- **Rust (`cargo`) + [`just`](https://just.systems/)** *(optional)* — enables studio preview PNGs
  and automated print-readiness checks via our Forma fork. Run `just forma-install` (also invoked
  automatically by `setup.sh` when both tools are installed). See `docs/forma.md`.
- **One of the following** to actually run the agents:
  - A local AI CLI on your PATH: [Claude Code](https://claude.com/claude-code), `pi`, `agy`
    (Antigravity), or `cursor-agent`.
  - Or no CLI at all — configure an Anthropic or OpenAI-compatible API key directly in the web
    UI's settings panel instead (see below).

## Quickstart

```bash
git clone <this repo>
cd 3d-printing-assistant
./setup.sh
```

`setup.sh` creates a local `.venv/`, installs the Python dependencies, checks for FreeCAD and a
local AI CLI (reporting what it finds either way), and creates your real `data/` files from the
tracked `.example.*` templates.

Then either:
- **Use Claude Code directly** — open this repo in Claude Code and use `/new-model` and the
  other workflow commands listed in `AGENTS.md`.
- **Use the web UI** — `.venv/bin/python3 scripts/webapp.py`, then open the printed
  `http://127.0.0.1:8799/?token=...` URL. Pick an agent from the dropdown at the top (any
  detected local CLI, or an API backend you've configured via the gear icon) and pick a feature
  from the sidebar.

**Set up your printer profile** — the web UI's printer-profile pill (top right) manages one or
more named profiles; picking one from the dropdown makes it the active profile every agent
reads. If you're not using the web UI, `setup.sh` also created `data/printer-profile.md` from a
template with placeholder values — edit it directly (see `data/README.md` for the fields), or
ask Claude Code "help me set up my printer profile" and it'll ask you for each value and write
the file itself. `data/projects.json` (your model log) works the same way and needs no setup —
agents append to it as you build things.

## Windows

Run `setup.sh` and the rest of this workflow under WSL — that's the same environment Claude Code
itself typically runs in on Windows.

## License

MIT — see `LICENSE`.
