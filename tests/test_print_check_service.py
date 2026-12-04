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
    seen_overrides = []
    svc = PrintCheckService(
        runner=runner,
        target_loader=lambda m: (seen_overrides.append(m) or target),
    )

    stl = tmp_path / "part.stl"
    stl.write_text("solid")
    rep = svc.assess(stl, material_override="TPU")
    assert seen_overrides == ["TPU"]
    assert rep.printable is None
    assert rep.printer_id == "anycubic_kobra_s1"
    assert rep.material_id == "TPU"
    assert rep.checks == {}
    assert rep.issues == []
    assert rep.stats == {}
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

    rep = svc.assess(stl)
    assert rep.printable is True
    assert rep.preview_png == str(tmp_path / "widget.preview.png")
    assert rep.heatmap_png == str(tmp_path / "widget.heatmap.png")
    assert rep.warnings == ["Your printer isn't in Forma's list; build-volume check used bambu_p1s"]
    assert str(stl) in calls[0] and str(tmp_path / "widget.heatmap.png") in calls[0]
    assert str(tmp_path / "widget.preview.png") in calls[1]
    assert len(calls) == 2

    known_target = PrintTarget("anycubic_kobra_s1", "PLA", 0.4, "Anycubic Kobra S1")
    svc_known = PrintCheckService(runner=FormaRunner(tc, run=fake_run), target_loader=lambda _m: known_target)
    rep_no_render = svc_known.assess(stl, render=False)
    assert rep_no_render.preview_png is None
    assert rep_no_render.warnings == []
    assert len(calls) == 3

    def fake_run_no_pid(cmd, **kw):
        return SimpleNamespace(returncode=0, stdout=json.dumps(_canned_json(True, None)), stderr="")

    svc_no_pid = PrintCheckService(runner=FormaRunner(tc, run=fake_run_no_pid), target_loader=lambda _m: target)
    assert svc_no_pid.assess(stl, render=False).warnings == []


def test_default_service_wiring(tmp_path):
    from scripts.print_check.service import default_service

    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "printer-profile.md").write_text(
        "- **Printer**: Anycubic Kobra S1\n- **Nozzle size**: 0.4mm\n- **Materials on hand**: PETG\n"
    )
    custom_md = tmp_path / "custom.md"
    custom_md.write_text(
        "- **Printer**: Bambu Lab P1S\n- **Nozzle size**: 0.4mm\n- **Materials on hand**: PLA\n"
    )
    tc = FormaToolchain(None, None)
    with mock.patch("scripts.print_check.service.FormaToolchain.locate", return_value=tc) as loc:
        svc_default = default_service(tmp_path)
        loc.assert_called_once_with(repo_root=tmp_path)
    assert svc_default.runner.toolchain == tc
    assert svc_default.target_loader(None).material_id == "PETG"
    assert svc_default.target_loader("PLA").material_id == "PLA"

    with mock.patch("scripts.print_check.service.FormaToolchain.locate", return_value=tc):
        svc_custom = default_service(tmp_path, profile_path=custom_md)
    assert svc_custom.target_loader(None).printer_id == "bambu_p1s"

    from scripts.print_check.profile import PrinterProfileError

    empty_root = tmp_path / "empty_root"
    svc_missing = default_service(empty_root)
    with pytest.raises(PrinterProfileError) as exc_info:
        svc_missing.target_loader(None)
    assert str(empty_root / "data" / "printer-profile.md") in str(exc_info.value)


def test_cli_exit_codes_and_json_output(tmp_path, capsys):
    profile_md = tmp_path / "printer-profile.md"
    profile_md.write_text(
        "- **Printer**: Anycubic Kobra S1\n"
        "- **Nozzle size**: 0.4mm\n"
        "- **Materials on hand**: PLA\n"
    )
    stl = tmp_path / "box.stl"
    stl.write_text("solid")

    with pytest.raises(SystemExit):
        cli.main(["--help"])
    help_text = " ".join(capsys.readouterr().out.split())
    assert help_text == (
        "usage: python -m scripts.print_check [-h] [--material MATERIAL] "
        "[--no-render] [--json] [--profile PROFILE] stl "
        "Render preview PNGs and run Forma print-readiness checks on an STL. "
        "positional arguments: "
        "stl Path to the STL file to check "
        "options: "
        "-h, --help show this help message and exit "
        "--material MATERIAL Override material (e.g. PLA, PETG, TPU) "
        "--no-render Skip 4-view studio preview PNG "
        "--json Print structured JSON output "
        "--profile PROFILE Path to printer-profile.md"
    )

    missing_stl = tmp_path / "missing.stl"
    assert cli.main([str(missing_stl), "--profile", str(profile_md)]) == 1
    assert f"STL file not found: {missing_stl}" in capsys.readouterr().err

    tc = FormaToolchain(forma_bin=Path("/bin/forma"), forma_print_bin=Path("/bin/forma-print"))

    def run_pass(cmd, **kw):
        return SimpleNamespace(returncode=0, stdout=json.dumps(_canned_json(True)), stderr="")

    from scripts.print_check.profile import load_print_target

    svc_pass = PrintCheckService(
        runner=FormaRunner(tc, run=run_pass),
        target_loader=lambda m=None: load_print_target(profile_md, m),
    )
    svc_spy = mock.Mock(wraps=svc_pass)
    with mock.patch("scripts.print_check.__main__.default_service", return_value=svc_spy) as ds:
        rc = cli.main([str(stl), "--profile", str(profile_md), "--material", "PLA", "--json"])
    ds.assert_called_once_with(cli.REPO_ROOT, profile_path=profile_md)
    svc_spy.assess.assert_called_once_with(stl, render=True, material_override="PLA")
    assert rc == 0
    raw_json = capsys.readouterr().out
    payload = json.loads(raw_json)
    assert raw_json == json.dumps(payload, indent=2) + "\n"
    assert payload["printable"] is True
    assert payload["summary"][0] == "Ready to print"

    def run_fail(cmd, **kw):
        code = 3 if cmd[0].endswith("forma-print") else 0
        return SimpleNamespace(returncode=code, stdout=json.dumps(_canned_json(False)), stderr="")

    svc_fail = PrintCheckService(
        runner=FormaRunner(tc, run=run_fail),
        target_loader=lambda m=None: load_print_target(profile_md, m),
    )
    svc_fail_spy = mock.Mock(wraps=svc_fail)
    with mock.patch("scripts.print_check.__main__.default_service", return_value=svc_fail_spy):
        rc_fail = cli.main([str(stl), "--profile", str(profile_md), "--no-render"])
    svc_fail_spy.assess.assert_called_once_with(stl, render=False, material_override=None)
    assert rc_fail == 3
    out_lines = capsys.readouterr().out.splitlines()
    assert "Fails: too big for your printer — part dimensions exceed usable build volume" in out_lines
    assert f"Heatmap: {tmp_path / 'box.heatmap.png'}" in out_lines
    assert not any(line.startswith("Preview:") for line in out_lines)

    svc_unavail = PrintCheckService(
        runner=FormaRunner(FormaToolchain(None, None)),
        target_loader=lambda m=None: PrintTarget("anycubic_kobra_s1", "PLA", 0.4, "Kobra S1", warnings=["w1"]),
    )
    with mock.patch("scripts.print_check.__main__.default_service", return_value=svc_unavail):
        assert cli.main([str(stl)]) == 1
    unavail_lines = capsys.readouterr().out.splitlines()
    assert "Note: w1" in unavail_lines
    assert f"Note: {MISSING_TOOLCHAIN_WARNING}" in unavail_lines

    from scripts.print_check.forma import FormaError

    svc_err = mock.Mock()
    svc_err.assess.side_effect = FormaError("boom err")
    with mock.patch("scripts.print_check.__main__.default_service", return_value=svc_err):
        assert cli.main([str(stl)]) == 1
    assert "boom err" in capsys.readouterr().err

    preview_txt = cli._format_text(
        SimpleNamespace(
            summary_lines=lambda: ["Ready to print"],
            warnings=["w"],
            preview_png="p.png",
            heatmap_png="h.png",
        )
    )
    assert preview_txt == "Ready to print\nNote: w\nPreview: p.png\nHeatmap: h.png"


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
