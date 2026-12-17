"""Subprocess wrapper around Forma (`forma` and `forma-print`) binaries."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Optional

from scripts.print_check.domain import PrintTarget

TIMEOUT_SECONDS = 120


class FormaError(RuntimeError):
    """Raised when a Forma subprocess fails or returns invalid output."""


def _find_bin(names: tuple[str, ...], search_dirs: list[Path]) -> Optional[Path]:
    for directory in search_dirs:
        for name in names:
            candidate = directory / name
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return candidate
    for name in names:
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


@dataclass(frozen=True)
class FormaToolchain:
    """Paths to `forma` and `forma-print` binaries."""

    forma_bin: Optional[Path]
    forma_print_bin: Optional[Path]

    @property
    def available(self) -> bool:
        return self.forma_bin is not None and self.forma_print_bin is not None

    @classmethod
    def locate(
        cls,
        env: Optional[Mapping[str, str]] = None,
        repo_root: Optional[Path] = None,
    ) -> FormaToolchain:
        """Locate binaries in $FORMA_BIN_DIR, <repo>/.tools/forma/bin, then PATH."""
        active_env = env if env is not None else os.environ
        dirs: list[Path] = []
        bin_dir = active_env.get("FORMA_BIN_DIR")
        if bin_dir:
            dirs.append(Path(bin_dir))
        if repo_root is not None:
            dirs.append(repo_root / ".tools" / "forma" / "bin")
        return cls(
            forma_bin=_find_bin(("sculta", "forma"), dirs),
            forma_print_bin=_find_bin(("sculta-print", "forma-print"), dirs),
        )


def _safe_load_script(stl_path: Path) -> str:
    resolved = str(stl_path.resolve())
    if any(ch in resolved for ch in ('"', "\n", "\r")):
        raise FormaError(f"Unsafe characters in STL path: {resolved!r}")
    return f"p = load({json.dumps(resolved)})\n"


class FormaRunner:
    """Invoke `forma render` and `forma-print check`."""

    def __init__(
        self,
        toolchain: FormaToolchain,
        run: Callable[..., Any] = subprocess.run,
    ) -> None:
        self.toolchain = toolchain
        self.run = run

    def render(
        self,
        stl: Path,
        out_png: Path,
        view: str = "quad",
        size: int = 512,
    ) -> Path:
        """Render an STL file to a PNG studio preview using `forma render`."""
        if self.toolchain.forma_bin is None:
            raise FormaError("`forma` binary not found")
        script = _safe_load_script(stl)
        stl_dir = str(stl.resolve().parent)
        script_name = "render.sculta" if self.toolchain.forma_bin.name == "sculta" else "render.forma"
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir) / script_name
            tmp_path.write_text(script)
            cmd = [
                str(self.toolchain.forma_bin),
                "render",
                "--allow-import-dir",
                stl_dir,
                "--view",
                view,
                "--size",
                str(size),
                "--out",
                str(out_png),
                str(tmp_path),
            ]
            proc = self.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_SECONDS)
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout or "").strip()
                raise FormaError(f"forma render failed (exit {proc.returncode}): {detail}")
            return out_png

    def check(
        self,
        stl: Path,
        target: PrintTarget,
        heatmap_png: Optional[Path] = None,
    ) -> dict[str, Any]:
        """Run `forma-print check --json` and return parsed JSON (accepting exit 0 or 3)."""
        if self.toolchain.forma_print_bin is None:
            raise FormaError("`forma-print` binary not found")
        cmd = [
            str(self.toolchain.forma_print_bin),
            "check",
            str(stl),
            "--unit",
            "mm",
            "--nozzle",
            str(target.nozzle_mm),
            "--material",
            target.material_id,
            "--json",
        ]
        if target.printer_id:
            cmd.extend(["--printer", target.printer_id])
        if heatmap_png is not None:
            cmd.extend(["--heatmap", str(heatmap_png)])

        proc = self.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_SECONDS)
        if proc.returncode not in (0, 3):
            detail = (proc.stderr or proc.stdout or "").strip()
            raise FormaError(f"forma-print check failed (exit {proc.returncode}): {detail}")
        try:
            return json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise FormaError(f"forma-print returned invalid JSON: {exc}") from exc
