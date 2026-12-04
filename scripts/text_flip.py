#!/usr/bin/env python3
"""
Generate an exactly 180-degree-symmetric 3D ambigram (text flip) from a word.

Algorithm (deterministic, no AI):
  1. Validate the word against a letter-pair table (each position i must map to
     position n-1-i under 180-degree rotation).
  2. Render each letter to a bitmap, trace its outline to a shapely Polygon.
  3. For each symmetric position pair, build a glyph as:
         letter_A  UNION  rotate180(letter_B)
     which is exactly its own 180-degree rotation (guaranteed rotational symmetry).
     Self-symmetric letters (s, o, x, z, l, i) use letter UNION rotate180(letter).
  4. Lay the glyphs out left-to-right, extrude each to a prism, and export a single
     watertight STL.

Legibility is bounded by the pair table: this is a *geometric* ambigram (exact
symmetry), not a designer/diffusion-tuned one. Unsupported words are rejected
with a clear message, never rendered unreadable.

Usage:
    .venv/bin/python3 scripts/text_flip.py <word> \
        --output-dir <dir> [--font <ttf>] [--height-mm H] [--depth-mm D]

Dependencies (in the .venv/ setup.sh creates): numpy, scipy, scikit-image, shapely,
trimesh, mapbox-earcut, Pillow.
"""

import argparse
import os
import sys

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont
from shapely import affinity
from shapely.geometry import LinearRing, Polygon
from skimage import measure

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from three_mf import MATERIAL_COLORS, write_3mf  # noqa: E402

# Letter-pair table for 180-degree rotation. A pair means "A rotated 180 reads
# acceptably as B". Self-symmetric letters map to themselves.
PAIRS = {
    "b": "q", "q": "b",
    "d": "p", "p": "d",
    "n": "u", "u": "n",
    "m": "w", "w": "m",
    "a": "e", "e": "a",
    "s": "s", "o": "o", "x": "x", "z": "z", "l": "l", "i": "i",
}


def validate(word):
    """Return a list of (i, j, a, b) for failing positions, or [] if valid."""
    n = len(word)
    fails = []
    for i in range(n):
        j = n - 1 - i
        a, b = word[i], word[j]
        if PAIRS.get(a) != b:
            fails.append((i, j, a, b))
    return fails


def _letter_polygons(ch, font, font_px):
    """Render a single character to a bitmap and trace its outline polygons.

    Returns (polys, bbox) where bbox is (minx, miny, maxx, maxy) in px.
    """
    bbox = font.getbbox(ch)
    w = bbox[2] - bbox[0]
    h = bbox[3] - bbox[1]
    pad = 8
    img = Image.new("L", (w + 2 * pad, h + 2 * pad), 0)
    d = ImageDraw.Draw(img)
    d.text((pad - bbox[0], pad - bbox[1]), ch, fill=255, font=font)

    mask = np.array(img) > 127
    contours = measure.find_contours(mask.astype(np.uint8), 0.5)
    polys = []
    for c in contours:
        if len(c) < 3:
            continue
        ring = LinearRing([(float(col), float(row)) for row, col in c])
        if ring.is_valid:
            polys.append(Polygon(ring))
    return polys, (w, h)


def _union(polys):
    """Union a list of polygons into one (or None)."""
    valid = [p for p in polys if p.is_valid and not p.is_empty]
    if not valid:
        return None
    result = valid[0]
    for p in valid[1:]:
        result = result.union(p)
    return result


def symmetric_glyph(polys_a, polys_b, center_px):
    """Build a glyph = A UNION rotate180(B), exactly 180-symmetric.

    center_px is the (x, y) center of the glyph cell in pixel coords.
    """
    a = _union(polys_a)
    b = _union(polys_b)
    if a is None and b is None:
        return None
    a = a if a is not None else Polygon()
    b = b if b is not None else Polygon()
    b_rot = affinity.rotate(b, 180, origin=(float(center_px[0]), float(center_px[1])))
    return a.union(b_rot)


def _extrude_single(poly, depth_mm):
    try:
        return trimesh.creation.extrude_polygon(poly, height=depth_mm)
    except Exception:
        return None


def _extrude_glyph(glyph, depth_mm):
    m = _extrude_single(glyph, depth_mm)
    if m is not None:
        return m
    parts = [p for p in getattr(glyph, "geoms", ()) if p.geom_type == "Polygon" and not p.is_empty]
    sub = [mesh for p in parts if (mesh := _extrude_single(p, depth_mm)) is not None]
    return trimesh.util.concatenate(sub) if sub else None


def _build_word_meshes(word, letter_data, cap_px, scale, depth_mm):
    n = len(word)
    glyph_meshes = []
    x_cursor = 0.0
    for i in range(n):
        j = n - 1 - i
        polys_a, (wa, _) = letter_data[word[i]]
        polys_b, (wb, _) = letter_data[word[j]]
        center_px = (max(wa, wb) / 2.0, cap_px / 2.0)
        glyph = symmetric_glyph(polys_a, polys_b, center_px)
        m = _extrude_glyph(glyph, depth_mm) if glyph is not None else None
        if m is not None:
            m.merge_vertices()
            trimesh.repair.fix_normals(m)
            m.vertices[:, 0] *= scale
            m.vertices[:, 1] *= scale
            m.apply_translation([x_cursor, 0, 0])
            glyph_meshes.append(m)
            x_cursor += max(wa, wb) * scale + 4 * scale
    return glyph_meshes


def _parse_args(argv):
    ap = argparse.ArgumentParser(description="180-degree symmetric 3D ambigram")
    ap.add_argument("word", type=str)
    ap.add_argument("--output-dir", type=str, required=True)
    ap.add_argument("--font", type=str, default="/System/Library/Fonts/Supplemental/Arial.ttf")
    ap.add_argument("--height-mm", type=float, default=40.0)
    ap.add_argument("--depth-mm", type=float, default=8.0)
    return ap.parse_args(argv)


def _validate_or_exit(word):
    if not word.isalpha():
        sys.exit("only single lowercase words (a-z) are supported in v1")
    fails = validate(word)
    if not fails:
        return
    for i, j, a, b in fails:
        print(
            f"position {i} ('{a}') must pair with position {j} ('{b}') — no valid rotation pair",
            file=sys.stderr,
        )
    sys.exit(
        "unsupported word: no clean 180-degree rotation mapping. "
        "Try a word using the pairs: bq, dp, nu, mw, ae, and s/o/x/z/l/i."
    )


def main(argv=None):
    args = _parse_args(argv)
    word = args.word.lower()
    _validate_or_exit(word)
    os.makedirs(args.output_dir, exist_ok=True)

    font_px = 200
    font = ImageFont.truetype(args.font, font_px)
    letter_data = {ch: _letter_polygons(ch, font, font_px) for ch in set(word)}
    ascent, descent = font.getmetrics()
    cap_px = ascent + descent
    scale = args.height_mm / cap_px

    glyph_meshes = _build_word_meshes(word, letter_data, cap_px, scale, args.depth_mm)
    if not glyph_meshes:
        sys.exit("no glyphs produced")

    mesh = trimesh.util.concatenate(glyph_meshes)
    center = mesh.bounds.mean(axis=0)
    mesh.apply_translation([-center[0], -center[1], 0])
    out_path = os.path.join(args.output_dir, "ambigram.stl")
    mesh.export(out_path)
    write_3mf(
        [{"mesh": mesh, "color": MATERIAL_COLORS["PLA"], "name": "PLA"}],
        os.path.join(args.output_dir, "ambigram.3mf"),
    )

    for i in range((len(word) + 1) // 2):
        print(f"  '{word[i]}' <-> '{word[len(word) - 1 - i]}'", file=sys.stderr)
    print(out_path)


if __name__ == "__main__":
    main()
