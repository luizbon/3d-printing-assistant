#!/usr/bin/env bash
# One-time setup for the 3D Printing Assistant: Python deps in a local venv,
# a FreeCAD check, an AI-backend check, and real data/ files from the
# tracked .example.* templates.
#
# Usage: ./setup.sh
#
# Windows: run this under WSL (the same environment Claude Code itself
# typically runs in on Windows) — it's a POSIX shell script.

set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

echo "== 3D Printing Assistant setup =="
echo

# --- Python venv + dependencies ---------------------------------------------
if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 not found on PATH. Install Python 3.9+ and re-run this script."
  exit 1
fi

if [ ! -d .venv ]; then
  echo "Creating virtual environment in .venv/ ..."
  python3 -m venv .venv
fi

echo "Installing Python dependencies into .venv/ ..."
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r requirements.txt
echo "Done. Run scripts with .venv/bin/python3, e.g.:"
echo "  .venv/bin/python3 scripts/webapp.py"
echo

# --- FreeCAD detection (macOS + Linux) --------------------------------------
echo "Checking for FreeCAD ..."
FREECAD_CMD=""
if command -v freecadcmd >/dev/null 2>&1; then
  FREECAD_CMD="$(command -v freecadcmd)"
elif command -v FreeCADCmd >/dev/null 2>&1; then
  FREECAD_CMD="$(command -v FreeCADCmd)"
else
  for candidate in \
    "/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd" \
    "/usr/bin/freecadcmd" \
    "/usr/local/bin/freecadcmd" \
    "/snap/freecad/current/usr/bin/freecadcmd" \
    /opt/freecad*/bin/freecadcmd \
  ; do
    if [ -x "$candidate" ]; then
      FREECAD_CMD="$candidate"
      break
    fi
  done
fi

if [ -n "$FREECAD_CMD" ]; then
  echo "Found FreeCAD: $FREECAD_CMD"
else
  echo "FreeCAD not found in any common location."
  echo "The cad-operator agent needs it to build models. Install from:"
  echo "  https://www.freecad.org/downloads.php"
fi
echo

# --- AI backend check --------------------------------------------------------
echo "Checking for a local AI harness (pi, claude, agy, cursor-agent) ..."
FOUND_HARNESS=""
for harness in pi claude agy cursor-agent; do
  if command -v "$harness" >/dev/null 2>&1; then
    FOUND_HARNESS="$FOUND_HARNESS $harness"
  fi
done

if [ -n "$FOUND_HARNESS" ]; then
  echo "Found:$FOUND_HARNESS"
else
  echo "No local AI CLI found on PATH."
  echo "You can either install one (e.g. Claude Code: https://claude.com/claude-code),"
  echo "or skip that entirely and configure an API key instead: start the web app"
  echo "(scripts/webapp.py) and use the gear icon next to the Agent dropdown to add"
  echo "an Anthropic or OpenAI-compatible backend."
fi
echo

# --- Optional Forma print-check binaries -------------------------------------
echo "Checking for Rust (cargo) and just to install Forma previews/checks ..."
if command -v cargo >/dev/null 2>&1 && command -v just >/dev/null 2>&1; then
  if ! just forma-install; then
    echo "Warning: 'just forma-install' failed — previews and print checks will be skipped until resolved."
  fi
else
  echo "cargo or just not found (optional). To enable studio previews and print checks later,"
  echo "install Rust (https://rustup.rs) and just, then run: just forma-install"
fi
echo

# --- data/ real files from tracked examples ---------------------------------
echo "Setting up data/ ..."
for example in data/*.example.*; do
  [ -e "$example" ] || continue
  real="${example/.example/}"
  if [ -e "$real" ]; then
    echo "  $real already exists, leaving it alone."
  else
    cp "$example" "$real"
    echo "  Created $real from $(basename "$example") — edit it with your real values."
  fi
done
echo

echo "== Setup complete =="
echo "Next: fill in data/projects.json and data/printer-profile.md, then run:"
echo "  .venv/bin/python3 scripts/webapp.py"
