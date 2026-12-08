"""Tests for scripts/slicer_settings.py."""

import json

from scripts import slicer_settings


def test_load_slicer_profile_parses_hardened_steel_and_defaults(tmp_path):
    md = tmp_path / "printer-profile.md"
    md.write_text(
        "# Printer Profile\n\n"
        "- **Printer**: Anycubic Kobra S1 (with ACE multi-material unit)\n"
        "- **Build volume**: 250 x 250 x 250 mm\n"
        "- **Nozzle size**: 0.4mm\n"
        "- **Nozzle type**: Hardened steel\n"
        "- **Materials on hand**: PETG, PLA\n"
        "- **Slicer**: Anycubic Slicer Next\n"
    )
    cfg = slicer_settings.load_slicer_profile(md)
    assert cfg.printer_model == "Anycubic Kobra S1"
    assert cfg.printer_settings_id == "Anycubic Kobra S1 0.4 nozzle - Hardened steel"
    assert cfg.nozzle_mm == 0.4
    assert cfg.nozzle_type == "hardened_steel"
    assert cfg.build_volume_mm == (250.0, 250.0, 250.0)
    assert cfg.default_material == "PETG"

    brass_cfg = slicer_settings.load_slicer_profile(md, nozzle_type_override="brass")
    assert brass_cfg.nozzle_type == "brass"
    assert brass_cfg.printer_settings_id == "Anycubic Kobra S1 0.4 nozzle"

    missing_cfg = slicer_settings.load_slicer_profile(tmp_path / "missing.md")
    assert missing_cfg.nozzle_type == "brass"
    assert missing_cfg.default_material == "PLA"

    bad_vol_md = tmp_path / "bad_vol.md"
    bad_vol_md.write_text("- **Build volume**: unknown\n- **Materials on hand**: PETG-CF\n")
    bad_vol_cfg = slicer_settings.load_slicer_profile(bad_vol_md)
    assert bad_vol_cfg.build_volume_mm == (250.0, 250.0, 250.0)
    assert bad_vol_cfg.default_material == "PETG"


def test_build_project_settings_single_filament_both_nozzle_options(tmp_path):
    md = tmp_path / "printer-profile.md"
    md.write_text(
        "- **Printer**: Anycubic Kobra S1\n"
        "- **Nozzle size**: 0.4mm\n"
        "- **Nozzle type**: Hardened steel\n"
        "- **Materials on hand**: PETG\n"
    )
    printer = slicer_settings.load_slicer_profile(md)
    slots = [slicer_settings.build_filament_slot("PETG", "#FED141", printer)]
    cfg = slicer_settings.build_project_settings(
        printer=printer,
        slots=slots,
        process_settings={"wall_loops": 3, "only_one_wall_top": False, "sparse_infill_density": "20%"},
    )

    assert cfg["nozzle_type"] == "hardened_steel"
    assert cfg["printer_settings_id"] == "Anycubic Kobra S1 0.4 nozzle - Hardened steel"
    assert cfg["inherits_group"] == [
        "0.20mm Standard @Anycubic Kobra S1 0.4 nozzle",
        "Anycubic PETG @Anycubic Kobra S1 0.4 nozzle",
        "Anycubic Kobra S1 0.4 nozzle",
    ]
    assert cfg["print_compatible_printers"] == [
        "Anycubic Kobra S1 0.4 nozzle",
        "Anycubic Kobra S1 0.4 nozzle - Hardened steel",
    ]
    assert "compatible_printers" not in cfg
    assert cfg["filament_type"] == ["PETG"]
    assert cfg["nozzle_temperature"] == ["245"]
    assert cfg["nozzle_temperature_HS"] == ["245"]
    assert cfg["nozzle_temperature_BRASS"] == ["230"]
    assert cfg["fan_max_speed"] == ["40"]
    assert cfg["fan_max_speed_HS"] == ["40"]
    assert cfg["fan_max_speed_BRASS"] == ["60"]
    assert cfg["wall_loops"] == "3"
    assert cfg["only_one_wall_top"] == "0"
    assert cfg["different_settings_to_system"] == [
        "only_one_wall_top;sparse_infill_density;wall_loops",
        "",
        "",
    ]

    brass_printer = slicer_settings.load_slicer_profile(md, nozzle_type_override="brass")
    brass_cfg = slicer_settings.build_project_settings(
        printer=brass_printer,
        slots=[slicer_settings.build_filament_slot("PETG", "#FED141", brass_printer)],
    )
    assert brass_cfg["nozzle_temperature"] == ["230"]
    assert brass_cfg["nozzle_temperature_HS"] == ["245"]
    assert brass_cfg["nozzle_temperature_BRASS"] == ["230"]


def test_build_project_settings_multi_filament_all_slots_and_nozzles(tmp_path):
    md = tmp_path / "printer-profile.md"
    md.write_text("- **Printer**: Anycubic Kobra S1\n- **Nozzle type**: Hardened steel\n")
    printer = slicer_settings.load_slicer_profile(md)
    slots = [
        slicer_settings.build_filament_slot("PLA", "#F5F5F0", printer),
        slicer_settings.build_filament_slot("PETG", "#FED141", printer),
        slicer_settings.build_filament_slot("TPU", "#111111", printer),
    ]
    cfg = slicer_settings.build_project_settings(
        printer=printer,
        slots=slots,
        process_settings={"print_settings_id": "Custom Print", "layer_height": 0.16, "seam_gap": ["10%"]},
    )

    assert cfg["print_settings_id"] == "Custom Print"
    assert cfg["layer_height"] == "0.16"
    assert cfg["filament_type"] == ["PLA", "PETG", "TPU"]
    assert cfg["filament_colour"] == ["#F5F5F0", "#FED141", "#111111"]
    assert cfg["nozzle_temperature_BRASS"] == ["210", "230", "210"]
    assert cfg["nozzle_temperature_HS"] == ["220", "245", "220"]
    assert cfg["fan_max_speed_BRASS"] == ["100", "60", "100"]
    assert cfg["fan_max_speed_HS"] == ["100", "40", "100"]
    assert len(cfg["flush_volumes_matrix"]) == 9
    assert cfg["flush_volumes_matrix"][0] == "0"
    assert cfg["flush_volumes_matrix"][1] == "280"
    assert cfg["flush_volumes_vector"] == ["140"] * 6
    assert cfg["filament_map"] == ["1", "1", "1"]

    empty_slots_cfg = slicer_settings.build_project_settings(printer=printer, slots=[])
    assert empty_slots_cfg["filament_type"] == ["PLA"]


def test_load_local_slicer_base_reads_system_and_user_presets(tmp_path):
    sys_mach = tmp_path / "system" / "Anycubic" / "machine"
    sys_proc = tmp_path / "system" / "Anycubic" / "process"
    sys_fila = tmp_path / "system" / "Anycubic" / "filament"
    usr_mach = tmp_path / "user" / "123" / "machine"
    usr_fila = tmp_path / "user" / "123" / "filament"
    for d in (sys_mach, sys_proc, sys_fila, usr_mach, usr_fila):
        d.mkdir(parents=True)

    (sys_mach / "Anycubic Kobra S1 0.4 nozzle.json").write_text(json.dumps({
        "type": "machine",
        "gcode_flavor": "klipper",
        "printer_model": "Anycubic Kobra S1",
    }))
    (usr_mach / "Anycubic Kobra S1 0.4 nozzle - Hardened steel.json").write_text(json.dumps({
        "nozzle_type": "hardened_steel",
    }))
    (sys_proc / "0.20mm Standard @Anycubic Kobra S1 0.4 nozzle.json").write_text(json.dumps({
        "type": "process",
        "print_settings_id": "0.20mm Standard @Anycubic Kobra S1 0.4 nozzle",
        "seam_position": "aligned",
    }))
    (sys_fila / "Anycubic PETG @acbase.json").write_text(json.dumps({
        "filament_density": ["1.27"],
        "nozzle_temperature": ["230"],
    }))
    (sys_fila / "Anycubic PETG @Anycubic Kobra S1 0.4 nozzle.json").write_text(json.dumps({
        "inherits": "Anycubic PETG @acbase",
        "nozzle_temperature_BRASS": ["232"],
    }))
    (usr_fila / "Anycubic PETG - Hardened Steel.json").write_text(json.dumps({
        "nozzle_temperature_HS": ["248"],
        "filament_max_volumetric_speed": ["8.5"],
        "filament_retraction_length": ["nil"],
    }))

    md = tmp_path / "printer-profile.md"
    md.write_text("- **Printer**: Anycubic Kobra S1\n- **Nozzle type**: Hardened steel\n")
    printer = slicer_settings.load_slicer_profile(md)
    base, fila_overrides = slicer_settings.load_local_slicer_base(
        printer,
        materials=["PETG", "PETG"],
        presets_root=tmp_path,
    )
    assert base["gcode_flavor"] == "klipper"
    assert base["seam_position"] == "aligned"
    assert "type" not in base
    assert fila_overrides["PETG"]["nozzle_temperature_HS"] == ["248"]
    assert fila_overrides["PETG"]["nozzle_temperature_BRASS"] == ["232"]

    cfg = slicer_settings.build_project_settings(
        printer=printer,
        slots=[slicer_settings.build_filament_slot("PETG", "#FED141", printer)],
        base_config=base,
        user_filament_overrides=fila_overrides,
    )
    assert cfg["nozzle_temperature"] == ["248"]
    assert cfg["nozzle_temperature_BRASS"] == ["232"]
    assert cfg["filament_max_volumetric_speed"] == ["8.5"]
    assert cfg["filament_retraction_length"] == ["0.8"]

    empty_base, empty_fila = slicer_settings.load_local_slicer_base(
        printer,
        materials=["PETG"],
        presets_root=tmp_path / "missing_root",
    )
    assert empty_base == {}
    assert empty_fila == {}
