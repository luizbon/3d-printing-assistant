"""Tests for scripts/print_check/profile.py."""

import pytest

from scripts.print_check.profile import PrinterProfileError, load_print_target, normalize_nozzle_type


def test_load_print_target_kobra_s1_default_first_material(tmp_path):
    md = tmp_path / "printer-profile.md"
    md.write_text(
        "# Printer Profile\n\n"
        "- **Printer**: Anycubic Kobra S1 (with ACE multi-material unit)\n"
        "- **Build volume**: 250 x 250 x 250 mm\n"
        "- **Nozzle size**: 0.4mm\n"
        "- **Nozzle type**: Hardened steel\n"
        "- **Materials on hand**: PLA, PETG, TPU 68D\n"
    )
    target = load_print_target(md)
    assert target.printer_id == "anycubic_kobra_s1"
    assert target.material_id == "PLA"
    assert target.nozzle_mm == 0.4
    assert target.nozzle_type == "hardened_steel"
    assert target.printer_name == "Anycubic Kobra S1 (with ACE multi-material unit)"
    assert target.warnings == []


def test_normalize_nozzle_type_variants():
    assert normalize_nozzle_type(None) == "brass"
    assert normalize_nozzle_type("Brass") == "brass"
    assert normalize_nozzle_type("Hardened steel") == "hardened_steel"
    assert normalize_nozzle_type("HS") == "hardened_steel"
    assert normalize_nozzle_type("0.4mm HS") == "hardened_steel"
    assert normalize_nozzle_type("Stainless steel") == "stainless_steel"


def test_load_print_target_tpu_68d_override_emits_stiffness_warning(tmp_path):
    md = tmp_path / "printer-profile.md"
    md.write_text(
        "- **Printer**: Anycubic Kobra S1\n"
        "- **Nozzle size**: 0.6 mm\n"
        "- **Materials on hand**: TPU 68D, PLA\n"
    )
    target = load_print_target(md)
    assert target.printer_id == "anycubic_kobra_s1"
    assert target.material_id == "TPU"
    assert target.nozzle_mm == 0.6
    assert target.warnings == ["Forma models TPU as 95A; your TPU 68D is stiffer"]

    petg_target = load_print_target(md, material_override="petg")
    assert petg_target.material_id == "PETG"
    assert petg_target.warnings == []

    tpu95 = load_print_target(md, material_override="TPU 95A")
    assert tpu95.material_id == "TPU"
    assert tpu95.warnings == []


def test_load_print_target_unknown_printer_returns_none_id(tmp_path):
    md = tmp_path / "printer-profile.md"
    md.write_text(
        "- **Printer**: Custom CoreXY Clone\n"
        "- **Nozzle size**: bad\n"
        "- **Materials on hand**: ABS\n"
    )
    target = load_print_target(md)
    assert target.printer_id is None
    assert target.material_id == "ABS"
    assert target.nozzle_mm == 0.4
    assert target.printer_name == "Custom CoreXY Clone"


def test_load_print_target_defaults_material_to_pla_when_empty(tmp_path):
    md = tmp_path / "printer-profile.md"
    md.write_text("- **Printer**: Bambu Lab P1S\n- **Nozzle size**: 0.4mm\n")
    target = load_print_target(md)
    assert target.printer_id == "bambu_p1s"
    assert target.material_id == "PLA"

    empty_md = tmp_path / "empty.md"
    empty_md.write_text("")
    empty_target = load_print_target(empty_md, material_override="   ")
    assert empty_target.printer_id is None
    assert empty_target.printer_name == ""
    assert empty_target.nozzle_mm == 0.4
    assert empty_target.material_id == "PLA"
    assert empty_target.warnings == []

    spaced_md = tmp_path / "spaced.md"
    spaced_md.write_text(
        "- **Printer**:  Anycubic   (2025) Kobra S1 \n"
        "- **Materials on hand**: PLA+ , PETG\n"
    )
    spaced_target = load_print_target(spaced_md)
    assert spaced_target.printer_id == "anycubic_kobra_s1"
    assert spaced_target.material_id == "PLA+"

    petg_cf = load_print_target(spaced_md, material_override="PETG CF")
    assert petg_cf.material_id == "PETG"

    exact_tpu = load_print_target(spaced_md, material_override="tpu")
    assert exact_tpu.material_id == "TPU"
    assert exact_tpu.warnings == []


def test_load_print_target_missing_file_raises_clear_error(tmp_path):
    missing = tmp_path / "missing.md"
    with pytest.raises(PrinterProfileError) as exc_info:
        load_print_target(missing)
    assert str(exc_info.value) == (
        f"Printer profile not found at {missing}. "
        "Please set up a printer profile in data/printer-profile.md (see data/README.md)."
    )
