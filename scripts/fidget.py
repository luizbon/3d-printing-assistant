#!/usr/bin/env python3
"""
Generate a printable fidget clicker in two variants:

  --keyboard : a real Cherry-MX keycap sits on a printed stem + housing + a
               printed leaf-spring detent that gives the click and return force.
  --printed  : fully 3D-printed (button + printed leaf-spring detent, no
               external parts).

All geometry is deterministic primitives + booleans via trimesh. The only
precision-critical part is the Cherry-MX stem cross (commonly cited as a
4.1 mm cross with 1.17 mm arms), drawn slightly undersized by the nozzle-derived
clearance and flagged for test-fit against the user's real keycap.

Usage:
    models/triposr/venv/bin/python scripts/fidget.py \
        --variant keyboard|printed --output-dir <dir> \
        [--width-mm W] [--height-mm H] [--depth-mm D] \
        [--clearance-mm C] [--wall-mm T]

Dependencies (all in the triposr venv): numpy, trimesh.
"""

import argparse
import json
import os
import sys

import numpy as np
import trimesh

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from three_mf import write_3mf, MATERIAL_COLORS


# --- helpers ---------------------------------------------------------------

def box(w, h, d):
    """Axis-aligned box centered at origin, dimensions (w, h, d)."""
    return trimesh.creation.box(extents=[w, h, d])


def cherry_stem_cross(stem_w=4.1, arm_w=1.17, clearance=0.0):
    """A Cherry-MX-compatible stem cross (male), slightly undersized by clearance.

    Returns a trimesh of two perpendicular boxes unioned.
    """
    s = stem_w - clearance
    a = arm_w - clearance
    if s <= 0 or a <= 0:
        raise ValueError("clearance too large for Cherry MX stem")
    bar1 = box(s, a, a)   # vertical bar in XY (cross in X/Y plane, extends Z)
    bar2 = box(a, s, a)
    return bar1.union(bar2)


def leaf_spring(length, width, thickness, angle_deg=15.0):
    """A thin angled cantilever (the printed leaf-spring detent)."""
    # a thin slab, then rotate about the Y axis by angle
    m = box(length, width, thickness)
    m.apply_transform(trimesh.transformations.rotation_matrix(
        np.radians(angle_deg), [0, 1, 0]))
    return m


# --- Option A: keyboard ----------------------------------------------------

def build_keyboard(args):
    w, h, d = args.width_mm, args.height_mm, args.depth_mm
    t = args.wall_mm
    c = args.clearance_mm

    parts = {}

    # Housing: outer box minus inner cavity (open top).
    outer = box(w, h, d)
    inner = box(w - 2 * t, h - 2 * t, d - t)  # cavity leaves a floor of t
    inner.apply_translation([0, 0, t / 2])    # shift cavity up (floor at bottom)
    housing = outer.difference(inner)
    parts["housing.stl"] = housing

    # Stem: Cherry cross tall enough to protrude, with a base flange for retention.
    stem_h = d - t + 6.0  # protrudes 6mm above the housing top
    # Build the cross directly at the correct Z height (no bbox scaling).
    s = 4.1 - c   # cross width, minus clearance
    a = 1.17 - c  # arm width, minus clearance
    bar1 = box(s, a, stem_h)
    bar2 = box(a, s, stem_h)
    stem = bar1.union(bar2)
    # base flange (a thin square under the cross) to catch under the housing top
    flange = box(8.0, 8.0, t)
    flange.apply_translation([0, 0, -stem_h / 2 + t / 2])  # flange at stem bottom
    stem = trimesh.util.concatenate([stem, flange])
    parts["stem.stl"] = stem

    # Leaf detent: a small angled tab on the housing floor that the stem base
    # snaps past on press.
    spring = leaf_spring(8.0, 4.0, t * 0.5, angle_deg=20.0)
    spring.apply_translation([0, 0, t / 2])
    parts["detent.stl"] = spring

    # Printed keycap (optional) with a female Cherry socket.
    if args.printed_keycap:
        cap = box(14.0, 14.0, 6.0)  # top face rounded would be nicer; keep simple
        socket = cherry_stem_cross(clearance=0.0)  # female socket = exact, stem is undersized
        socket.apply_scale([1, 1, 6.0 / (socket.bounds[1,2]-socket.bounds[0,2])])
        cap = cap.difference(socket)
        parts["keycap.stl"] = cap

    return parts


# --- Option B: printed -----------------------------------------------------

def build_printed(args):
    w, h, d = args.width_mm, args.height_mm, args.depth_mm
    t = args.wall_mm
    c = args.clearance_mm

    parts = {}

    # Housing: open-topped box with a button guide.
    outer = box(w, h, d)
    inner = box(w - 2 * t, h - 2 * t, d - t)
    inner.apply_translation([0, 0, t / 2])
    housing = outer.difference(inner)
    parts["housing.stl"] = housing

    # Button: top plate + stem + retention flange, with an integrated leaf spring.
    button_w = w - 2 * t - c
    button_h = h - 2 * t - c
    top = box(button_w, button_h, t)
    stem = box(button_w * 0.4, button_h * 0.4, d - t + 4.0)
    stem.apply_translation([0, 0, -(d - t + 4.0) / 2 + t / 2])
    flange = box(button_w * 0.6, button_h * 0.6, t)
    flange.apply_translation([0, 0, -t / 2])
    button = trimesh.util.concatenate([top, stem, flange])
    parts["button.stl"] = button

    # Leaf spring detent: a printed cantilever that snaps past a bump on press.
    spring = leaf_spring(button_w * 0.5, 4.0, t * 0.5, angle_deg=18.0)
    spring.apply_translation([0, 0, t / 2])
    parts["spring.stl"] = spring

    return parts


def main():
    ap = argparse.ArgumentParser(description="Printable fidget clicker")
    ap.add_argument("--variant", required=True, choices=["keyboard", "printed"])
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--width-mm", type=float, default=45.0)
    ap.add_argument("--height-mm", type=float, default=30.0)
    ap.add_argument("--depth-mm", type=float, default=15.0)
    ap.add_argument("--clearance-mm", type=float, default=0.4)
    ap.add_argument("--wall-mm", type=float, default=2.0)
    ap.add_argument("--printed-keycap", action="store_true")
    args = ap.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    if args.variant == "keyboard":
        parts = build_keyboard(args)
    else:
        parts = build_printed(args)

    manifest = {"variant": args.variant, "parts": {}}
    for fname, mesh in parts.items():
        path = os.path.join(args.output_dir, fname)
        mesh.export(path)
        manifest["parts"][fname] = {
            "vertices": len(mesh.vertices),
            "faces": len(mesh.faces),
            "watertight": mesh.is_watertight,
        }
        status = "watertight" if mesh.is_watertight else "NOT WATERtight"
        print(f"  {fname}: {len(mesh.vertices)}v/{len(mesh.faces)}f {status}",
              file=sys.stderr)

    with open(os.path.join(args.output_dir, "parts.json"), "w") as f:
        json.dump(manifest, f, indent=2)

    # Colored 3MF combining all parts (single material default: PLA).
    colored = [{"mesh": m, "color": MATERIAL_COLORS["PLA"], "name": "PLA"}
               for m in parts.values()]
    write_3mf(colored, os.path.join(args.output_dir, "model.3mf"))

    print(os.path.abspath(args.output_dir))


if __name__ == "__main__":
    main()
