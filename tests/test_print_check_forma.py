"""Tests for scripts/print_check/forma.py."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.print_check.domain import PrintTarget
from scripts.print_check.forma import FormaError, FormaRunner, FormaToolchain


def _make_exec(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\nexit 0\n")
    path.chmod(0o755)
    return path


def test_toolchain_locate_priority(tmp_path, monkeypatch):
    env_dir = tmp_path / "env_bin"
    repo_dir = tmp_path / "repo"
    tools_dir = repo_dir / ".tools" / "forma" / "bin"
    _make_exec(tools_dir / "forma")
    _make_exec(tools_dir / "forma-print")
    _make_exec(env_dir / "forma")

    monkeypatch.setattr("shutil.which", lambda _name: None)

    tc_env = FormaToolchain.locate(env={"FORMA_BIN_DIR": str(env_dir)}, repo_root=repo_dir)
    assert tc_env.forma_bin == env_dir / "forma"
    assert tc_env.forma_print_bin == tools_dir / "forma-print"
    assert tc_env.available is True

    tc_repo = FormaToolchain.locate(env={}, repo_root=repo_dir)
    assert tc_repo.forma_bin == tools_dir / "forma"
    assert tc_repo.forma_print_bin == tools_dir / "forma-print"

    tc_missing = FormaToolchain.locate(env={}, repo_root=tmp_path / "empty")
    assert tc_missing.available is False
    assert tc_missing.forma_bin is None
    assert tc_missing.forma_print_bin is None


def test_runner_render_writes_escaped_script_and_cleans_up(tmp_path):
    tc = FormaToolchain(forma_bin=Path("/bin/forma"), forma_print_bin=Path("/bin/forma-print"))
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        seen["kw"] = kw
        seen["script"] = Path(cmd[-1]).read_text()
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    stl = tmp_path / "part with spaces.stl"
    stl.write_text("solid")
    out_png = tmp_path / "part.preview.png"
    runner = FormaRunner(tc, run=fake_run)
    res = runner.render(stl, out_png, view="iso", size=256)

    assert res == out_png
    assert seen["cmd"][0] == "/bin/forma"
    assert seen["cmd"][1] == "render"
    assert "--allow-import-dir" in seen["cmd"]
    assert str(stl.resolve().parent) in seen["cmd"]
    assert "--view" in seen["cmd"] and "iso" in seen["cmd"]
    assert "--size" in seen["cmd"] and "256" in seen["cmd"]
    assert "--out" in seen["cmd"] and str(out_png) in seen["cmd"]
    assert seen["kw"]["timeout"] == 120
    assert seen["script"] == f"p = load({json.dumps(str(stl.resolve()))})\n"
    assert not Path(seen["cmd"][-1]).exists()


def test_runner_render_rejects_unsafe_paths_and_errors(tmp_path):
    tc = FormaToolchain(forma_bin=Path("/bin/forma"), forma_print_bin=Path("/bin/forma-print"))
    runner = FormaRunner(tc, run=lambda *a, **kw: SimpleNamespace(returncode=1, stdout="", stderr="bad stl"))

    bad_quote = tmp_path / 'bad"name.stl'
    with pytest.raises(FormaError, match="Unsafe"):
        runner.render(bad_quote, tmp_path / "out.png")

    bad_newline = tmp_path / "bad\nname.stl"
    with pytest.raises(FormaError, match="Unsafe"):
        runner.render(bad_newline, tmp_path / "out.png")

    with pytest.raises(FormaError, match="bad stl"):
        runner.render(tmp_path / "ok.stl", tmp_path / "out.png")

    no_bin = FormaRunner(FormaToolchain(None, None))
    with pytest.raises(FormaError, match="forma"):
        no_bin.render(tmp_path / "ok.stl", tmp_path / "out.png")


@pytest.mark.parametrize("exit_code", [0, 3])
def test_runner_check_accepts_exit_0_and_3(tmp_path, exit_code):
    tc = FormaToolchain(forma_bin=Path("/bin/forma"), forma_print_bin=Path("/bin/forma-print"))
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        seen["kw"] = kw
        return SimpleNamespace(
            returncode=exit_code,
            stdout=json.dumps({"printable": exit_code == 0, "printer_id": "anycubic_kobra_s1"}),
            stderr="",
        )

    target = PrintTarget("anycubic_kobra_s1", "PLA", 0.4, "Anycubic Kobra S1")
    runner = FormaRunner(tc, run=fake_run)
    data = runner.check(tmp_path / "box.stl", target, heatmap_png=tmp_path / "hm.png")

    assert data["printable"] is (exit_code == 0)
    assert "--printer" in seen["cmd"]
    assert "anycubic_kobra_s1" in seen["cmd"]
    assert "--unit" in seen["cmd"] and "mm" in seen["cmd"]
    assert "--nozzle" in seen["cmd"] and "0.4" in seen["cmd"]
    assert "--material" in seen["cmd"] and "PLA" in seen["cmd"]
    assert "--heatmap" in seen["cmd"]
    assert seen["kw"]["timeout"] == 120


@pytest.mark.parametrize("exit_code", [1, 2])
def test_runner_check_raises_on_exit_1_or_2(tmp_path, exit_code):
    tc = FormaToolchain(forma_bin=Path("/bin/forma"), forma_print_bin=Path("/bin/forma-print"))
    runner = FormaRunner(
        tc,
        run=lambda *a, **kw: SimpleNamespace(returncode=exit_code, stdout="", stderr="invalid flag or mesh"),
    )
    target = PrintTarget(None, "PLA", 0.4, "Unknown")
    with pytest.raises(FormaError, match="invalid flag or mesh"):
        runner.check(tmp_path / "box.stl", target)


def test_runner_check_omits_printer_flag_when_none_and_handles_bad_json(tmp_path):
    tc = FormaToolchain(forma_bin=Path("/bin/forma"), forma_print_bin=Path("/bin/forma-print"))
    seen = {}

    def bad_json(cmd, **kw):
        seen["cmd"] = cmd
        return SimpleNamespace(returncode=0, stdout="not json", stderr="")

    runner = FormaRunner(tc, run=bad_json)
    target = PrintTarget(None, "TPU", 0.6, "Custom")
    with pytest.raises(FormaError, match="invalid JSON"):
        runner.check(tmp_path / "box.stl", target)
    assert "--printer" not in seen["cmd"]

    no_bin = FormaRunner(FormaToolchain(Path("/bin/forma"), None))
    with pytest.raises(FormaError, match="forma-print"):
        no_bin.check(tmp_path / "box.stl", target)
