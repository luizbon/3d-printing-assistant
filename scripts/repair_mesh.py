#!/usr/bin/env python3
"""
Repair + scale + orient a raw TripoSR mesh into a watertight, print-ready STL.

Uses trimesh (already a TripoSR dependency) rather than FreeCAD's Part workbench,
because FreeCAD's mesh -> shape -> mesh round-trip DROPS degenerate faces that
TripoSR commonly emits, leaving the exported STL non-watertight. trimesh repairs
losslessly and is the right tool for the "make it printable" step of /image-to-3d.

Usage:
    models/triposr/venv/bin/python scripts/repair_mesh.py <input> \
        --output <out.stl> [--target-longest 120] [--orientation flat|standing|relief]
"""

import argparse
import sys

import numpy as np
import trimesh


def main():
    ap = argparse.ArgumentParser(description="Repair a raw mesh into a watertight STL")
    ap.add_argument("input", type=str, help="Path to the input mesh (OBJ/STL)")
    ap.add_argument("--output", type=str, required=True, help="Output STL path")
    ap.add_argument(
        "--target-longest",
        type=float,
        default=120.0,
        help="Scale so the longest axis is this many mm (default 120)",
    )
    ap.add_argument(
        "--orientation",
        type=str,
        default="flat",
        choices=["flat", "standing", "relief"],
        help="Which axis faces up: flat/relief = smallest extent up, standing = largest up",
    )
    args = ap.parse_args()

    mesh = trimesh.load(args.input, force="mesh")
    print(
        f"loaded: {len(mesh.vertices)} verts, {len(mesh.faces)} faces, "
        f"watertight={mesh.is_watertight}",
        file=sys.stderr,
    )

    # --- repair (trimesh 5.x API) -----------------------------------------
    # TripoSR's marching-cubes output is deeply non-manifold (edges shared by
    # 3+ faces) and full of degenerate triangles. The only reliable path to a
    # clean, decimatable mesh is a full process/weld + repair, not the
    # per-feature methods below (which leave ~1.2M non-manifold edges).
    mesh = trimesh.Trimesh(
        vertices=mesh.vertices,
        faces=mesh.faces,
        process=True,  # weld verts, drop degenerates, fix winding
        validate=True,
    )
    mesh.merge_vertices()
    mesh.remove_infinite_values()
    trimesh.repair.fix_normals(mesh)
    trimesh.repair.fill_holes(mesh)
    mesh.remove_unreferenced_vertices()

    # --- orientation: choose which physical axis is "up" -------------------
    ext = np.ptp(mesh.vertices, axis=0)  # (x, y, z) lengths
    if args.orientation in ("flat", "relief"):
        up_idx = int(np.argmin(ext))  # smallest extent becomes Z
    else:  # standing
        up_idx = int(np.argmax(ext))  # largest extent becomes Z

    if up_idx != 2:
        # Permute vertex columns so the chosen axis becomes Z. Face indices
        # reference rows, so they stay valid. (This may include a reflection,
        # which is harmless for a print.)
        perm = [i for i in range(3) if i != up_idx] + [up_idx]
        mesh.vertices = mesh.vertices[:, perm]

    # --- scale -------------------------------------------------------------
    ext = np.ptp(mesh.vertices, axis=0)
    longest = float(ext.max())
    mesh.apply_scale(args.target_longest / longest)

    # --- center XY, seat on Z=0 -------------------------------------------
    bounds = mesh.bounds  # (2, 3): [min, max]
    center_xy = bounds.mean(axis=0)[:2]
    z_min = bounds[0][2]
    mesh.apply_translation([-center_xy[0], -center_xy[1], -z_min])

    mesh.export(args.output)

    print(
        f"repaired: {len(mesh.vertices)} verts, {len(mesh.faces)} faces, "
        f"watertight={mesh.is_watertight}",
        file=sys.stderr,
    )
    print(f"extents (mm): {np.ptp(mesh.vertices, axis=0).round(1)}", file=sys.stderr)
    print(args.output)


if __name__ == "__main__":
    main()
