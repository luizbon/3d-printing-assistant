#!/usr/bin/env bash
# One-time setup for the 3D Printing Assistant: Python deps in a local venv,
# a Forma check/install, an AI CLI check, and real data/ files from the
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
echo "Done. Run print checks and 3MF exports with .venv/bin/python3, e.g.:"
echo "  .venv/bin/python3 -m scripts.print_check models/<name>.stl"
echo "  .venv/bin/python3 scripts/three_mf.py models/<name>.3mf --stl models/<name>.stl"
echo

# --- Forma / Sculta detection & installation --------------------------------
echo "Checking for Sculta/Forma (sculta/forma + sculta-print/forma-print) ..."
FORMA_CMD=""
if [ -n "${FORMA_BIN_DIR:-}" ] && [ -x "${FORMA_BIN_DIR}/sculta" ]; then
  FORMA_CMD="${FORMA_BIN_DIR}/sculta"
elif [ -n "${FORMA_BIN_DIR:-}" ] && [ -x "${FORMA_BIN_DIR}/forma" ]; then
  FORMA_CMD="${FORMA_BIN_DIR}/forma"
elif [ -x ".tools/forma/bin/sculta" ]; then
  FORMA_CMD=".tools/forma/bin/sculta"
elif [ -x ".tools/forma/bin/forma" ]; then
  FORMA_CMD=".tools/forma/bin/forma"
elif command -v sculta >/dev/null 2>&1; then
  FORMA_CMD="$(command -v sculta)"
elif command -v forma >/dev/null 2>&1; then
  FORMA_CMD="$(command -v forma)"
fi

if [ -n "$FORMA_CMD" ]; then
  echo "Found CAD engine: $FORMA_CMD"
elif command -v cargo >/dev/null 2>&1 && command -v just >/dev/null 2>&1; then
  echo "Installing pinned Sculta/Forma binaries via just forma-install ..."
  if ! just forma-install; then
    echo "Warning: 'just forma-install' failed — cad-operator and print checks need Sculta/Forma until resolved."
  fi
else
  echo "Sculta/Forma not found, and cargo or just is missing."
  echo "Install Rust (https://rustup.rs) and just, then run: just forma-install"
fi
echo

# --- AI CLI check -----------------------------------------------------------
echo "Checking for a local AI coding CLI (claude, agy, pi, cursor-agent) ..."
FOUND_CLI=""
for cli in claude agy pi cursor-agent; do
  if command -v "$cli" >/dev/null 2>&1; then
    FOUND_CLI="$FOUND_CLI $cli"
  fi
done

if [ -n "$FOUND_CLI" ]; then
  echo "Found:$FOUND_CLI"
else
  echo "No local AI CLI found on PATH."
  echo "Install Claude Code (https://claude.com/claude-code) or another local AI CLI"
  echo "that reads AGENTS.md / CLAUDE.md, then open this repository and run /new-model."
fi
echo

# --- Verify Sculta/Forma print-check binary ---------------------------------
if [ ! -x ".tools/forma/bin/sculta-print" ] && [ ! -x ".tools/forma/bin/forma-print" ] && ! command -v sculta-print >/dev/null 2>&1 && ! command -v forma-print >/dev/null 2>&1; then
  if command -v cargo >/dev/null 2>&1 && command -v just >/dev/null 2>&1; then
    echo "Installing sculta-print via just forma-install ..."
    if ! just forma-install; then
      echo "Warning: 'just forma-install' failed — previews and print checks will be skipped until resolved."
    fi
  fi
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
echo "Next: update data/printer-profile.md (see data/README.md), then open this repo"
echo "in Claude Code (or your local AI CLI) and run /new-model."
