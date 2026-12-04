"""Tests for scripts/text_flip.py."""

from pathlib import Path
from unittest import mock

import pytest
import trimesh

from scripts import text_flip


def _box_extrude(poly, height=1.0, **_kw):
    minx, miny, maxx, maxy = poly.bounds
    m = trimesh.creation.box((max(maxx - minx, 0.1), max(maxy - miny, 0.1), height))
    m.apply_translation([(minx + maxx) / 2, (miny + maxy) / 2, height / 2])
    return m


def test_text_flip_validate_and_main(tmp_path):
    assert text_flip.validate("sos") == []
    assert len(text_flip.validate("cat")) > 0

    font_path = "/System/Library/Fonts/Supplemental/Arial.ttf"
    if not Path(font_path).exists():
        pytest.skip("Arial.ttf not installed")

    out_dir = tmp_path / "out"
    with mock.patch("trimesh.creation.extrude_polygon", side_effect=_box_extrude):
        text_flip.main(["sos", "--output-dir", str(out_dir), "--height-mm", "30", "--depth-mm", "6"])

    stl = out_dir / "ambigram.stl"
    assert stl.exists()
    assert (out_dir / "ambigram.3mf").exists()
    mesh = trimesh.load(stl, force="mesh")
    assert len(mesh.vertices) > 0 and len(mesh.faces) > 0

    with pytest.raises(SystemExit):
        text_flip.main(["cat", "--output-dir", str(out_dir)])
    with pytest.raises(SystemExit):
        text_flip.main(["123", "--output-dir", str(out_dir)])
