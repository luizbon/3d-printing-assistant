"""Tests for scripts/print_check/service.py and CLI __main__.py."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
import trimesh

from scripts.print_check import __main__ as cli
from scripts.print_check.domain import PrintTarget
from scripts.print_check.forma import FormaRunner, FormaToolchain
from scripts.print_check.service import MISSING_TOOLCHAIN_WARNING, PrintCheckService

REPO_ROOT = Path(__file__).resolve().parent.parent


def _canned_json(printable=True, printer_id="anycubic_kobra_s1"):
    return {
        "printable": printable,
        "printer_id": printer_id,
        "material_id": "PLA",
        "checks": {"build_volume": "pass" if printable else "fail"},
        "issues": []
        if printable
        else [
            {
                "check": "build_volume",
                "severity": "Critical",
                "message": "part dimensions exceed usable build volume",
                "count": 12,
                "affected_faces": [0],
                "location_mm": None,
                "measured_value": 300.0,
                "threshold_value": 250.0,
            }
        ],
        "stats": {"total_mass_g": 8.0, "total_time_min": 12.0},
    }


def test_service_missing_toolchain_returns_warning_without_crashing(tmp_path):
    runner = FormaRunner(FormaToolchain(None, None))
    target = PrintTarget("anycubic_kobra_s1", "TPU", 0.4, "Anycubic Kobra S1", warnings=["stiffer TPU"])
    svc = PrintCheckService(runner=runner, target_loader=lambda _m: target)

    stl = tmp_path / "part.stl"
    stl.write_text("solid")
    rep = svc.assess(stl)
    assert rep.printable is None
    assert rep.preview_png is None
    assert rep.heatmap_png is None
    assert rep.warnings == ["stiffer TPU", MISSING_TOOLCHAIN_WARNING]


def test_service_assess_adds_unknown_printer_warning_and_paths(tmp_path):
    tc = FormaToolchain(forma_bin=Path("/bin/forma"), forma_print_bin=Path("/bin/forma-print"))
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        if cmd[0].endswith("forma-print"):
            return SimpleNamespace(returncode=0, stdout=json.dumps(_canned_json(True, "bambu_p1s")), stderr="")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    target = PrintTarget(None, "PLA", 0.4, "Mystery Printer")
    svc = PrintCheckService(runner=FormaRunner(tc, run=fake_run), target_loader=lambda _m: target)
    stl = tmp_path / "widget.stl"
    stl.write_text("solid")

    rep = svc.assess(stl, render=True)
    assert rep.printable is True
    assert rep.preview_png == str(tmp_path / "widget.preview.png")
    assert rep.heatmap_png == str(tmp_path / "widget.heatmap.png")
    assert rep.warnings == ["Your printer isn't in Forma's list; build-volume check used bambu_p1s"]
    assert len(calls) == 2

    rep_no_render = svc.assess(stl, render=False)
    assert rep_no_render.preview_png is None
    assert len(calls) == 3


def test_cli_exit_codes_and_json_output(tmp_path, capsys):
    profile_md = tmp_path / "printer-profile.md"
    profile_md.write_text(
        "- **Printer**: Anycubic Kobra S1\n"
        "- **Nozzle size**: 0.4mm\n"
        "- **Materials on hand**: PLA\n"
    )
    stl = tmp_path / "box.stl"
    stl.write_text("solid")

    assert cli.main([str(tmp_path / "missing.stl"), "--profile", str(profile_md)]) == 1

    tc = FormaToolchain(forma_bin=Path("/bin/forma"), forma_print_bin=Path("/bin/forma-print"))

    def run_pass(cmd, **kw):
        return SimpleNamespace(returncode=0, stdout=json.dumps(_canned_json(True)), stderr="")

    from scripts.print_check.profile import load_print_target

    svc_pass = PrintCheckService(
        runner=FormaRunner(tc, run=run_pass),
        target_loader=lambda m=None: load_print_target(profile_md, m),
    )
    with mock.patch("scripts.print_check.__main__.default_service", return_value=svc_pass):
        rc = cli.main([str(stl), "--profile", str(profile_md), "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["printable"] is True
    assert payload["summary"][0] == "Ready to print"

    def run_fail(cmd, **kw):
        code = 3 if cmd[0].endswith("forma-print") else 0
        return SimpleNamespace(returncode=code, stdout=json.dumps(_canned_json(False)), stderr="")

    svc_fail = PrintCheckService(
        runner=FormaRunner(tc, run=run_fail),
        target_loader=lambda m=None: load_print_target(profile_md, m),
    )
    with mock.patch("scripts.print_check.__main__.default_service", return_value=svc_fail):
        rc_fail = cli.main([str(stl), "--profile", str(profile_md), "--no-render"])
    assert rc_fail == 3
    out_text = capsys.readouterr().out
    assert "Fails: too big for your printer" in out_text


def test_integration_real_forma_binaries(tmp_path):
    tc = FormaToolchain.locate(repo_root=REPO_ROOT)
    if not tc.available:
        pytest.skip("Forma binaries not installed — run `just forma-install`")

    profile_md = tmp_path / "printer-profile.md"
    profile_md.write_text(
        "- **Printer**: Anycubic Kobra S1\n"
        "- **Nozzle size**: 0.4mm\n"
        "- **Materials on hand**: PLA\n"
    )
    stl = tmp_path / "small_box.stl"
    trimesh.creation.box((30.0, 20.0, 10.0)).export(stl)

    from scripts.print_check.profile import load_print_target

    svc = PrintCheckService(
        runner=FormaRunner(tc),
        target_loader=lambda m=None: load_print_target(profile_md, m),
    )
    report = svc.assess(stl, render=True)
    assert report.printable is True
    assert report.printer_id == "anycubic_kobra_s1"
    preview = Path(report.preview_png)
    heatmap = Path(report.heatmap_png)
    assert preview.exists() and preview.stat().st_size > 0
    assert heatmap.exists() and heatmap.stat().st_size > 0
