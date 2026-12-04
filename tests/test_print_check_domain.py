"""Tests for scripts/print_check/domain.py."""

from scripts.print_check.domain import CheckIssue, PrintReadinessReport, PrintTarget


def _canned_ok():
    return {
        "printable": True,
        "printer_id": "anycubic_kobra_s1",
        "material_id": "PLA",
        "checks": {
            "bed_adhesion": "pass",
            "bridges": "pass",
            "build_volume": "pass",
            "clearance": "pass",
            "floating_islands": "pass",
            "material_and_swaps": "pass",
            "overhangs": "pass",
            "wall_thickness": "pass",
            "watertight": "pass",
        },
        "issues": [],
        "stats": {
            "volume_mm3": 12000.0,
            "volume_cm3": 12.0,
            "size_mm": [40.0, 30.0, 10.0],
            "part_mass_g": 5.4,
            "total_mass_g": 5.4,
            "print_time_min": 6.4,
            "total_time_min": 6.4,
            "extra_ignored": 999,
        },
        "face_severities": [0, 1, 2, 3],
    }


def _canned_fail():
    return {
        "printable": False,
        "printer_id": "anycubic_kobra_s1",
        "material_id": "PLA",
        "checks": {"build_volume": "fail", "bed_adhesion": "warn"},
        "issues": [
            {
                "check": "bed_adhesion",
                "severity": "Warning",
                "message": "low bed contact area",
                "count": 1,
                "affected_faces": [3, 8],
                "location_mm": [0.0, 0.0, -10.0],
                "measured_value": 6.0,
                "threshold_value": 100.0,
            },
            {
                "check": "build_volume",
                "severity": "Critical",
                "message": "part dimensions exceed usable build volume",
                "count": 12,
                "affected_faces": [0, 1],
                "location_mm": None,
                "measured_value": 300.0,
                "threshold_value": 250.0,
            },
            {
                "check": "wall_thickness",
                "severity": "Critical",
                "message": "thin wall 0.30 mm",
                "count": 2,
                "affected_faces": [4],
                "location_mm": [1.0, 2.0, 3.0],
                "measured_value": 0.3,
                "threshold_value": 0.84,
            },
        ],
        "stats": {
            "total_mass_g": 12.34,
            "total_time_min": 18.2,
        },
        "face_severities": [2, 2],
    }


def test_print_target_defaults():
    target = PrintTarget("anycubic_kobra_s1", "PLA", 0.4, "Anycubic Kobra S1")
    assert target.warnings == []


def test_from_forma_json_drops_face_severities_and_extra_stats():
    report = PrintReadinessReport.from_forma_json(
        _canned_ok(),
        preview_png="models/a.preview.png",
        heatmap_png="models/a.heatmap.png",
        warnings=["note 1"],
    )
    assert report.printable is True
    assert report.printer_id == "anycubic_kobra_s1"
    assert report.material_id == "PLA"
    assert report.preview_png == "models/a.preview.png"
    assert report.heatmap_png == "models/a.heatmap.png"
    assert report.warnings == ["note 1"]
    assert "extra_ignored" not in report.stats
    assert report.stats["volume_mm3"] == 12000.0
    assert report.summary_lines() == [
        "Ready to print",
        "About 5.4 g of PLA, roughly 6 min",
    ]


def test_summary_lines_orders_critical_before_warning_with_plain_names():
    report = PrintReadinessReport.from_forma_json(_canned_fail())
    assert len(report.issues) == 3
    assert report.issues[0].location_mm == (0.0, 0.0, -10.0)
    assert report.issues[1].location_mm is None
    assert report.issues[1].measured_value == 300.0
    assert report.issues[1].threshold_value == 250.0
    lines = report.summary_lines()
    assert lines == [
        "Fails: too big for your printer — part dimensions exceed usable build volume",
        "Fails: walls too thin — thin wall 0.30 mm",
        "Worth a look: may not stick to the bed — low bed contact area",
        "About 12.3 g of PLA, roughly 18 min",
    ]


def test_summary_lines_fallbacks_for_none_and_empty_fail():
    unavail = PrintReadinessReport(
        printable=None,
        printer_id=None,
        material_id="PETG",
        checks={},
        issues=[],
        stats={},
        preview_png=None,
        heatmap_png=None,
        warnings=[],
    )
    assert unavail.summary_lines() == ["Print check unavailable"]

    empty_fail = PrintReadinessReport(
        printable=False,
        printer_id="bambu_p1s",
        material_id="PLA",
        checks={"overhangs": "fail"},
        issues=[],
        stats={},
        preview_png=None,
        heatmap_png=None,
        warnings=[],
    )
    assert empty_fail.summary_lines() == ["Not printable"]

    custom = CheckIssue.from_dict({"check": "custom_thing", "severity": "Critical", "message": "bad"})
    assert custom.check == "custom_thing"
    assert custom.count == 1
