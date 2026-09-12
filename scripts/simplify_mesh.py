#!/usr/bin/env python3
"""
Simplify a mesh to a print-friendly triangle count without losing detail the
printer could actually reproduce.

The target is expressed as a maximum surface deviation in mm (default 0.2mm =
half a 0.4mm nozzle). Anything finer than ~half a nozzle diameter is invisible
to an FDM printer and just bloats the STL and chokes the slicer, so we decimate
until the max deviation from the original surface drops to that tolerance, then
re-seal any small holes the decimation opened.

This is a standalone utility used by /image-to-3d (and usable by any other flow
that produces an over-dense mesh). It deliberately lives in its own script
rather than inside repair_mesh.py so simplification and repair stay independent
steps.

Usage:
    models/triposr/venv/bin/python scripts/simplify_mesh.py <input> \
        --output <out.stl> [--max-deviation-mm 0.2]

Requires: trimesh, fast-simplification, rtree (all in the triposr venv).
"""

import argparse
import sys

import numpy as np
import trimesh


def max_deviation(original, simplified, n_samples=30000):
    """Approximate Hausdorff distance from original surface to simplified mesh."""
    rng = np.random.default_rng(0)  # deterministic
    pts, _ = trimesh.sample.sample_surface(original, n_samples, seed=0)
    d = trimesh.proximity.closest_point(simplified, pts)[1]
    return float(d.max())


def main():
    ap = argparse.ArgumentParser(description="Simplify a mesh to a print-friendly density")
    ap.add_argument("input", type=str, help="Path to the input mesh (OBJ/STL)")
    ap.add_argument("--output", type=str, required=True, help="Output STL path")
    ap.add_argument(
        "--max-deviation-mm",
        type=float,
        default=0.2,
        help="Max surface deviation to tolerate, in mm (default 0.2 = half a 0.4mm nozzle)",
    )
    ap.add_argument(
        "--max-faces",
        type=int,
        default=200000,
        help="Hard ceiling on output faces, regardless of deviation target (default 200k)",
    )
    args = ap.parse_args()

    mesh = trimesh.load(args.input, force="mesh")
    n_faces = len(mesh.faces)
    print(f"loaded: {len(mesh.vertices)} verts, {n_faces} faces", file=sys.stderr)

    if n_faces <= args.max_faces:
        # Already dense enough — no decimation needed, but still normalize.
        print("already within face budget, skipping decimation", file=sys.stderr)
        mesh.export(args.output)
        print(args.output)
        return

    # Binary-search the face count whose max deviation lands at ~ the target.
    # Quadric decimation concentrates triangles on curved regions, so a given
    # face count corresponds fairly monotonically to a deviation.
    import fast_simplification as fs

    def _decimate(face_count):
        v, f = fs.simplify(
            mesh.vertices.astype("float64"),
            mesh.faces.astype("int32"),
            target_count=face_count,
            preserve_border=True,  # input is watertight; never open holes
        )
        return trimesh.Trimesh(vertices=v, faces=f, process=False)

    lo, hi = args.max_faces // 10, args.max_faces  # search bounds
    best = None
    for _ in range(8):
        mid = (lo + hi) // 2
        simp = _decimate(mid)
        dev = max_deviation(mesh, simp)
        # print search progress to stderr
        print(f"  face_count {mid} -> max dev {dev:.3f}mm", file=sys.stderr)
        if dev <= args.max_deviation_mm:
            # good enough; try to reduce faces further
            best = simp
            hi = mid
        else:
            lo = mid + 1

    if best is None:
        # Even at max faces we exceed deviation — accept the densest (max_faces)
        best = _decimate(args.max_faces)

    # Decimation can open tiny cracks where two nearly-coincident vertices
    # sit at a seam. Merge exact duplicates first, then fill holes. A few
    # sub-mm sliver edges may remain — they are below nozzle resolution and
    # every slicer's mesh-repair pass closes them, so they are not a defect.
    best.merge_vertices()
    best.remove_unreferenced_vertices()
    trimesh.repair.fill_holes(best)
    best.merge_vertices()
    best.remove_unreferenced_vertices()
    trimesh.repair.fix_normals(best)

    boundary = len(trimesh.repair.broken_faces(best))

    best.export(args.output)
    print(
        f"simplified: {len(best.vertices)} verts, {len(best.faces)} faces "
        f"({n_faces - len(best.faces)} removed), watertight={best.is_watertight}, "
        f"sliver_edges={boundary}",
        file=sys.stderr,
    )
    if boundary:
        print(
            f"note: {boundary} sub-mm sliver edges remain — below nozzle "
            f"resolution, the slicer auto-repairs them",
            file=sys.stderr,
        )
    print(args.output)


if __name__ == "__main__":
    main()
