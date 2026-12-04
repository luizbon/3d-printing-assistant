"""Tests for scripts/three_mf.py."""

import zipfile

import pytest
import trimesh

from scripts import three_mf


def test_parse_color_variants():
    assert three_mf.parse_color(None) is None
    assert three_mf.parse_color("#ff00aa") == (255, 0, 170)
    assert three_mf.parse_color(" 10, 20, 30 ") == (10, 20, 30)
    assert three_mf.parse_color([1, 2, 3]) == (1, 2, 3)
    assert three_mf.parse_color("invalid") is None
    assert three_mf.parse_color([1, 2]) is None


def test_write_3mf_and_main(tmp_path):
    stl_path = tmp_path / "box.stl"
    out_path = tmp_path / "out.3mf"
    trimesh.creation.box((10, 10, 5)).export(stl_path)

    three_mf.main([str(out_path), "--stl", str(stl_path), "--material", "petg", "--color", "10,20,30"])
    assert out_path.exists()
    with zipfile.ZipFile(out_path) as zf:
        names = set(zf.namelist())
        assert {"[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model"} == names
        xml = zf.read("3D/3dmodel.model").decode("utf-8")
        assert 'name="PETG"' in xml
        assert 'displaycolor="#0A141E"' in xml

    with pytest.raises(SystemExit):
        three_mf.main([str(out_path)])
