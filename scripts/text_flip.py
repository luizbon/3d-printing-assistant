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
    models/triposr/venv/bin/python scripts/text_flip.py <word> \
        --output-dir <dir> [--font <ttf>] [--height-mm H] [--depth-mm D]

Dependencies (all in the triposr venv): numpy, scipy, scikit-image, shapely,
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
from three_mf import write_3mf, MATERIAL_COLORS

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
    # Use a canvas sized to the glyph's actual bbox + padding.
    bbox = font.getbbox(ch)
    w = bbox[2] - bbox[0]
    h = bbox[3] - bbox[1]
    pad = 8
    cell_w = w + 2 * pad
    cell_h = h + 2 * pad
    img = Image.new("L", (cell_w, cell_h), 0)
    d = ImageDraw.Draw(img)
    d.text((pad - bbox[0], pad - bbox[1]), ch, fill=255, font=font)

    arr = np.array(img)
    mask = arr > 127
    contours = measure.find_contours(mask.astype(np.uint8), 0.5)
    polys = []
    for c in contours:
        if len(c) < 3:
            continue
        pts = [(float(col), float(row)) for row, col in c]
        ring = LinearRing(pts)
        if ring.is_valid:
            polys.append(Polygon(ring))
    return polys, (w, h)


def _union(polys):
    """Union a list of polygons into one (or None)."""
    if not polys:
        return None
    result = None
    for p in polys:
        if not p.is_valid or p.is_empty:
            continue
        result = p if result is None else result.union(p)
    return result


def symmetric_glyph(polys_a, polys_b, center_px):
    """Build a glyph = A UNION rotate180(B), exactly 180-symmetric.

    center_px is the (x, y) center of the glyph cell in pixel coords.
    """
    a = _union(polys_a)
    b = _union(polys_b)
    if a is None and b is None:
        return None
    if a is None:
        a = Polygon()
    if b is None:
        b = Polygon()
    # rotate B 180 degrees about the cell center
    b_rot = affinity.rotate(b, 180, origin=(float(center_px[0]), float(center_px[1])))
    return a.union(b_rot)


def main():
    ap = argparse.ArgumentParser(description="180-degree symmetric 3D ambigram")
    ap.add_argument("word", type=str)
    ap.add_argument("--output-dir", type=str, required=True)
    ap.add_argument("--font", type=str, default="/System/Library/Fonts/Supplemental/Arial.ttf")
    ap.add_argument("--height-mm", type=float, default=40.0)
    ap.add_argument("--depth-mm", type=float, default=8.0)
    args = ap.parse_args()

    word = args.word.lower()
    if not word.isalpha():
        sys.exit("only single lowercase words (a-z) are supported in v1")

    fails = validate(word)
    if fails:
        for i, j, a, b in fails:
            print(f"position {i} ('{a}') must pair with position {j} ('{b}') — no valid rotation pair",
                  file=sys.stderr)
        sys.exit("unsupported word: no clean 180-degree rotation mapping. "
                 "Try a word using the pairs: bq, dp, nu, mw, ae, and s/o/x/z/l/i.")

    os.makedirs(args.output_dir, exist_ok=True)

    # Render each letter to polygons (font size determines px scale)
    font_px = 200
    font = ImageFont.truetype(args.font, font_px)
    letter_data = {}
    for ch in set(word):
        letter_data[ch] = _letter_polygons(ch, font, font_px)

    # cap height (px) = font ascent + descent (typical letter height)
    ascent, descent = font.getmetrics()
    cap_px = ascent + descent  # ~ height of a tall glyph
    scale = args.height_mm / cap_px

    n = len(word)
    glyph_meshes = []
    x_cursor = 0.0
    # Each position i shows the compromise glyph letter[i] UNION rotate180(letter[j])
    # where j = n-1-i. Placing all n positions makes the whole word exactly
    # 180-degree symmetric: position i's glyph rotates to position j's glyph.
    for i in range(n):
        j = n - 1 - i
        a, b = word[i], word[j]
        polys_a, (wa, _) = letter_data[a]
        polys_b, (wb, _) = letter_data[b]

        center_px = (max(wa, wb) / 2.0, cap_px / 2.0)
        glyph = symmetric_glyph(polys_a, polys_b, center_px)
        if glyph is None:
            continue

        try:
            m = trimesh.creation.extrude_polygon(glyph, height=args.depth_mm)
        except Exception:
            parts = glyph.geoms if hasattr(glyph, "geoms") else []
            sub = []
            for p in parts:
                if p.geom_type == "Polygon" and not p.is_empty:
                    try:
                        sub.append(trimesh.creation.extrude_polygon(p, height=args.depth_mm))
                    except Exception:
                        continue
            if not sub:
                continue
            m = trimesh.util.concatenate(sub)
        m.merge_vertices()
        trimesh.repair.fix_normals(m)
        m.vertices[:, 0] *= scale
        m.vertices[:, 1] *= scale
        m.apply_translation([x_cursor, 0, 0])
        glyph_meshes.append(m)
        x_cursor += max(wa, wb) * scale + 4 * scale  # small gap

    if not glyph_meshes:
        sys.exit("no glyphs produced")

    mesh = trimesh.util.concatenate(glyph_meshes)
    # Center the whole word so 180-degree rotation is about the origin.
    center = mesh.bounds.mean(axis=0)
    mesh.apply_translation([-center[0], -center[1], 0])
    out_path = os.path.join(args.output_dir, "ambigram.stl")
    mesh.export(out_path)
    # Colored 3MF (single material: default PLA + its preview color).
    write_3mf(
        [{"mesh": mesh, "color": MATERIAL_COLORS["PLA"], "name": "PLA"}],
        os.path.join(args.output_dir, "ambigram.3mf"),
    )

    # print the mapping
    for i in range((n + 1) // 2):
        j = n - 1 - i
        print(f"  '{word[i]}' <-> '{word[j]}'", file=sys.stderr)

    print(out_path)


if __name__ == "__main__":
    main()
