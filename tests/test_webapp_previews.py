"""Tests for scripts/webapp_previews.py."""

from unittest import mock

from scripts import webapp_previews
from scripts.print_check.domain import PrintReadinessReport


def _report(preview=None, heatmap=None, printable=True, warnings=None):
    return PrintReadinessReport(
        printable=printable,
        printer_id="anycubic_kobra_s1",
        material_id="PLA",
        checks={"build_volume": "pass"},
        issues=[],
        stats={"total_mass_g": 10.0, "total_time_min": 15.0},
        preview_png=preview,
        heatmap_png=heatmap,
        warnings=list(warnings or []),
    )


def test_augment_appends_unique_pngs_and_collects_checks(tmp_path):
    (tmp_path / "models").mkdir()
    stl_rel = "models/box.stl"
    stl2_rel = "models/box2.stl"
    preview = str(tmp_path / "models" / "box.preview.png")
    heatmap = str(tmp_path / "models" / "box.heatmap.png")

    svc = mock.Mock()
    svc.assess.side_effect = [
        _report(preview=preview, heatmap=heatmap, warnings=["stiffer TPU"]),
        _report(preview=preview, heatmap=heatmap, warnings=[]),
    ]

    files, checks = webapp_previews.augment(
        tmp_path,
        ["models/readme.txt", stl_rel, "models/box.3mf", "models/box.preview.png", stl2_rel],
        svc,
    )
    assert svc.assess.call_args_list == [
        mock.call((tmp_path / "models" / "box.stl").resolve()),
        mock.call((tmp_path / "models" / "box2.stl").resolve()),
    ]
    assert files == [
        "models/readme.txt",
        "models/box.stl",
        "models/box.3mf",
        "models/box.preview.png",
        "models/box2.stl",
        "models/box.heatmap.png",
    ]
    assert checks[0] == {
        "file": "models/box.stl",
        "printable": True,
        "summary": ["Ready to print", "About 10.0 g of PLA, roughly 15 min"],
        "warnings": ["stiffer TPU"],
    }
    assert checks[1]["file"] == "models/box2.stl"


def test_augment_handles_traversal_and_exceptions_gracefully(tmp_path):
    svc = mock.Mock()
    svc.assess.side_effect = RuntimeError("forma crashed")

    (tmp_path / "models").mkdir()
    files, checks = webapp_previews.augment(
        tmp_path,
        ["../escape.stl", "models/broken.stl", "models/note.txt"],
        svc,
    )
    assert files == ["../escape.stl", "models/broken.stl", "models/note.txt"]
    assert checks == [
        {
            "file": "../escape.stl",
            "printable": None,
            "summary": [],
            "warnings": ["Skipped invalid path: ../escape.stl"],
        },
        {
            "file": "models/broken.stl",
            "printable": None,
            "summary": [],
            "warnings": ["forma crashed"],
        },
    ]


def test_augment_handles_outside_repo_png_and_none_png(tmp_path):
    (tmp_path / "models").mkdir()
    svc = mock.Mock()
    svc.assess.return_value = _report(preview="/outside/preview.png", heatmap=None, printable=False)
    files, checks = webapp_previews.augment(tmp_path, ["models/p.stl"], svc)
    assert files == ["models/p.stl", "/outside/preview.png"]
    assert checks[0]["printable"] is False
