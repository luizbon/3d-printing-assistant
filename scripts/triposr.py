#!/usr/bin/env python3
"""
Local single-image -> 3D mesh inference using TripoSR (MIT).

This is the project's first script-backed command. It is a deterministic binary
call, not agent reasoning: photo in, raw .obj mesh out. The raw mesh is then
handed to the cad-operator agent for scale/solidify/orient -> printable STL.

Nothing leaves the machine: inference runs locally on Apple Silicon (MPS) with
CPU fallback.

Usage:
    models/triposr/venv/bin/python scripts/triposr.py <image> \
        --output-dir <dir> [--device mps|cpu] [--resolution 256]
"""

import argparse
import os
import sys

# --- Path setup: make the TripoSR clone importable -------------------------
# The clone lives under the gitignored models/ path. It must exist before this
# script can run (see the implementation plan's setup steps).
TRIPOSR_DIR = os.environ.get(
    "TRIPOSR_DIR",
    os.path.join(os.path.dirname(__file__), "..", "models", "triposr", "TripoSR"),
)
if not os.path.isdir(TRIPOSR_DIR):
    sys.exit(
        "TripoSR not found at %s — run the setup steps in "
        "docs/superpowers/plans/2026-09-12-image-to-3d.md first." % TRIPOSR_DIR
    )
sys.path.insert(0, TRIPOSR_DIR)

# --- torchmcubes shim -------------------------------------------------------
# torchmcubes is a compiled CUDA extension that does NOT build on Apple
# Silicon. It is only used for marching-cubes surface extraction. PyMCubes is a
# pure-Python/numpy marching-cubes implementation with prebuilt wheels, so we
# substitute it here by registering a drop-in `torchmcubes` module before the
# TripoSR code imports it.
#
# IMPORTANT: torchmcubes returns vertices in (z, y, x) order (TripoSR's
# isosurface.py swaps them back with v_pos[..., [2, 1, 0]]). PyMCubes returns
# (x, y, z). We replicate torchmcubes's convention so the vendored TripoSR code
# runs unmodified.
import types  # noqa: E402

import mcubes  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402


def _marching_cubes(vol, thresh):
    vol_np = vol.detach().cpu().numpy()
    # PyMCubes returns (x, y, z) vertices; torchmcubes returns (z, y, x).
    verts_xyz, faces = mcubes.marching_cubes(vol_np, float(thresh))
    verts = np.ascontiguousarray(verts_xyz[:, [2, 1, 0]])
    return (
        # float32: MPS does not support float64 tensors.
        torch.from_numpy(verts).to(vol.device, dtype=torch.float32),
        torch.from_numpy(np.ascontiguousarray(faces)).to(vol.device, dtype=torch.long),
    )


_torchmcubes_shim = types.ModuleType("torchmcubes")
_torchmcubes_shim.marching_cubes = _marching_cubes
sys.modules["torchmcubes"] = _torchmcubes_shim

# --- Real imports (after the shim is in place) -----------------------------
import numpy as _np  # noqa: E402
from PIL import Image  # noqa: E402

from tsr.system import TSR  # noqa: E402
from tsr.utils import remove_background, resize_foreground  # noqa: E402

import rembg  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Local image-to-3D via TripoSR")
    parser.add_argument("image", type=str, help="Path to the input image")
    parser.add_argument("--output-dir", type=str, required=True)
    parser.add_argument("--device", type=str, default="mps")
    parser.add_argument("--resolution", type=int, default=256)
    parser.add_argument("--chunk-size", type=int, default=8192)
    parser.add_argument("--no-remove-bg", action="store_true")
    parser.add_argument("--foreground-ratio", type=float, default=0.85)
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    # Resolve device (MPS on Apple Silicon, CPU fallback)
    device = args.device
    if device == "mps" and not torch.backends.mps.is_available():
        print("MPS unavailable, falling back to CPU", file=sys.stderr)
        device = "cpu"

    print(f"Loading TripoSR model (device={device})...", file=sys.stderr)
    model = TSR.from_pretrained(
        "stabilityai/TripoSR", config_name="config.yaml", weight_name="model.ckpt"
    )
    model.renderer.set_chunk_size(args.chunk_size)
    model.to(device)

    # Background removal + foreground centering (same as upstream run.py)
    if args.no_remove_bg:
        image = _np.array(Image.open(args.image).convert("RGB"))
    else:
        rembg_session = rembg.new_session()
        image = remove_background(Image.open(args.image), rembg_session)
        image = resize_foreground(image, args.foreground_ratio)
        image = _np.array(image).astype(_np.float32) / 255.0
        image = image[:, :, :3] * image[:, :, 3:4] + (1 - image[:, :, 3:4]) * 0.5
        image = Image.fromarray((image * 255.0).astype(_np.uint8))

    print("Running inference...", file=sys.stderr)
    with torch.no_grad():
        scene_codes = model([image], device=device)

    print("Extracting mesh...", file=sys.stderr)
    meshes = model.extract_mesh(
        scene_codes, has_vertex_color=True, resolution=args.resolution
    )

    out_mesh_path = os.path.join(args.output_dir, "mesh.obj")
    meshes[0].export(out_mesh_path)

    # The command file captures this line to learn where the mesh went.
    print(out_mesh_path)


if __name__ == "__main__":
    main()
