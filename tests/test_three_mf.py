"""Tests for scripts/three_mf.py."""

import json
import xml.etree.ElementTree as ET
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


def test_write_3mf_single_material_embeds_slicer_and_both_nozzles(tmp_path):
    profile = tmp_path / "printer-profile.md"
    profile.write_text(
        "- **Printer**: Anycubic Kobra S1\n"
        "- **Build volume**: 250 x 250 x 250 mm\n"
        "- **Nozzle size**: 0.4mm\n"
        "- **Nozzle type**: Hardened steel\n"
        "- **Materials on hand**: PETG\n"
    )
    stl_path = tmp_path / "box.stl"
    out_path = tmp_path / "out.3mf"
    trimesh.creation.box((10, 10, 5)).export(stl_path)

    three_mf.main([
        str(out_path),
        "--stl", str(stl_path),
        "--material", "petg",
        "--color", "10,20,30",
        "--profile", str(profile),
        "--process-settings", '{"wall_loops": 3, "sparse_infill_density": "20%"}',
        "--no-local-presets",
    ])
    assert out_path.exists()
    with zipfile.ZipFile(out_path) as zf:
        names = set(zf.namelist())
        assert {
            "[Content_Types].xml",
            "_rels/.rels",
            "3D/3dmodel.model",
            "3D/_rels/3dmodel.model.rels",
            "3D/Objects/Object_1.model",
            "Metadata/project_settings.config",
            "Metadata/model_settings.config",
            "Metadata/slice_info.config",
        } == names
        xml = zf.read("3D/3dmodel.model").decode("utf-8")
        assert 'name="PETG"' in xml
        assert 'displaycolor="#0A141E"' in xml
        assert "BambuStudio-2.0.0.7" in xml

        cfg = json.loads(zf.read("Metadata/project_settings.config"))
        assert cfg["nozzle_type"] == "hardened_steel"
        assert cfg["filament_type"] == ["PETG"]
        assert cfg["nozzle_temperature"] == ["245"]
        assert cfg["nozzle_temperature_HS"] == ["245"]
        assert cfg["nozzle_temperature_BRASS"] == ["230"]
        assert cfg["wall_loops"] == "3"
        assert cfg["sparse_infill_density"] == "20%"

    with pytest.raises(SystemExit):
        three_mf.main([str(out_path)])


def test_write_3mf_multi_filament_deduplicates_slots_and_keeps_all_nozzle_opts(tmp_path):
    profile = tmp_path / "printer-profile.md"
    profile.write_text("- **Printer**: Anycubic Kobra S1\n- **Nozzle type**: Brass\n")
    proc_file = tmp_path / "process.json"
    proc_file.write_text(json.dumps({"wall_loops": 4, "enable_support": True}))

    stl_a = tmp_path / "a.stl"
    stl_b = tmp_path / "b.stl"
    stl_c = tmp_path / "c.stl"
    trimesh.creation.box((10, 10, 5)).apply_translation([-20, 0, 2.5]).export(stl_a)
    trimesh.creation.box((10, 10, 5)).apply_translation([0, 0, 2.5]).export(stl_b)
    trimesh.creation.box((10, 10, 5)).apply_translation([20, 0, 2.5]).export(stl_c)

    out_path = tmp_path / "multi.3mf"
    three_mf.main([
        str(out_path),
        "--stl", str(stl_a), "--material", "PLA", "--color", "#FF0000", "--part-name", "red_pla",
        "--stl", str(stl_b), "--material", "PETG", "--color", "#FED141", "--part-name", "yellow_petg",
        "--stl", str(stl_c), "--material", "PLA", "--color", "#FF0000", "--part-name", "red_pla_2",
        "--profile", str(profile),
        "--process-settings", str(proc_file),
        "--no-local-presets",
    ])

    with zipfile.ZipFile(out_path) as zf:
        cfg = json.loads(zf.read("Metadata/project_settings.config"))
        assert cfg["nozzle_type"] == "brass"
        assert cfg["filament_type"] == ["PLA", "PETG"]
        assert cfg["filament_colour"] == ["#FF0000", "#FED141"]
        assert cfg["nozzle_temperature"] == ["210", "230"]
        assert cfg["nozzle_temperature_BRASS"] == ["210", "230"]
        assert cfg["nozzle_temperature_HS"] == ["220", "245"]
        assert cfg["fan_max_speed_BRASS"] == ["100", "60"]
        assert cfg["fan_max_speed_HS"] == ["100", "40"]
        assert cfg["wall_loops"] == "4"
        assert cfg["enable_support"] == "1"

        model_settings = ET.fromstring(zf.read("Metadata/model_settings.config"))
        extruders = [
            obj.find("./metadata[@key='extruder']").attrib["value"]
            for obj in model_settings.findall("./object")
        ]
        assert extruders == ["1", "2", "1"]
