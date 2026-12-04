"""Tests for scripts/osm_map_colorize.py."""

import json
from unittest import mock

import pytest
import trimesh

from scripts import osm_map_colorize


def _box_extrude(poly, height=1.0, **_kw):
    minx, miny, maxx, maxy = poly.bounds
    m = trimesh.creation.box((max(maxx - minx, 0.1), max(maxy - miny, 0.1), height))
    m.apply_translation([(minx + maxx) / 2, (miny + maxy) / 2, height / 2])
    return m


def test_osm_map_colorize_main(tmp_path):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()
    (in_dir / "meta.json").write_text(json.dumps({"bbox": [-22.91, -43.13, -22.90, -43.12]}))
    cache = {
        "elements": [
            {
                "type": "way",
                "tags": {"height": "8"},
                "geometry": [
                    {"lat": -22.906, "lon": -43.126},
                    {"lat": -22.906, "lon": -43.1255},
                    {"lat": -22.9055, "lon": -43.1255},
                    {"lat": -22.9055, "lon": -43.126},
                    {"lat": -22.906, "lon": -43.126},
                ],
            },
            {
                "type": "way",
                "tags": {"building:levels": "5"},
                "geometry": [
                    {"lat": -22.904, "lon": -43.124},
                    {"lat": -22.904, "lon": -43.1235},
                    {"lat": -22.9035, "lon": -43.1235},
                    {"lat": -22.9035, "lon": -43.124},
                    {"lat": -22.904, "lon": -43.124},
                ],
            },
        ]
    }
    (in_dir / "osm_cache.json").write_text(json.dumps(cache))

    with mock.patch("trimesh.creation.extrude_polygon", side_effect=_box_extrude):
        osm_map_colorize.main(["--input-dir", str(in_dir), "--output-dir", str(out_dir), "--longest-mm", "80"])

    palette = json.loads((out_dir / "palette.json").read_text())
    assert [c["role"] for c in palette["colors"]] == ["base_slab", "fallback_low_rise", "mid_rise"]
    assert (out_dir / "color_00.stl").exists()
    assert (out_dir / "color_01.stl").exists()
    assert (out_dir / "color_02.stl").exists()

    with pytest.raises(SystemExit):
        osm_map_colorize.main(["--input-dir", str(tmp_path / "missing"), "--output-dir", str(out_dir)])
