"""Tests for scripts/painter.py."""

import json
from unittest import mock

import pytest
import trimesh
from PIL import Image

from scripts import painter


def _box_extrude(poly, height=1.0, **_kw):
    minx, miny, maxx, maxy = poly.bounds
    m = trimesh.creation.box((max(maxx - minx, 0.1), max(maxy - miny, 0.1), height))
    m.apply_translation([(minx + maxx) / 2, (miny + maxy) / 2, height / 2])
    return m


def test_painter_main_produces_stls_3mf_and_palette(tmp_path):
    img_path = tmp_path / "in.png"
    out_dir = tmp_path / "out"
    img = Image.new("RGB", (32, 32), (240, 240, 240))
    for x in range(4, 14):
        for y in range(4, 14):
            img.putpixel((x, y), (220, 30, 30))
    for x in range(18, 28):
        for y in range(18, 28):
            img.putpixel((x, y), (30, 60, 220))
    img.save(img_path)

    with mock.patch("trimesh.creation.extrude_polygon", side_effect=_box_extrude):
        painter.main([str(img_path), "--output-dir", str(out_dir), "--colors", "3", "--width-mm", "60"])

    palette = json.loads((out_dir / "palette.json").read_text())
    assert len(palette["colors"]) == 3
    assert (out_dir / "model.3mf").exists()
    stl_files = list(out_dir.glob("color_*.stl"))
    assert len(stl_files) == 3

    with pytest.raises(SystemExit):
        painter.main([str(img_path), "--output-dir", str(out_dir), "--colors", "1"])
