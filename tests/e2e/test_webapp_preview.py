"""Browser e2e test verifying inline preview images and print checks in the web UI."""

from __future__ import annotations

import base64
import json
import re
import socket
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# 1x1 transparent PNG
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.mark.e2e
def test_webapp_renders_preview_image_and_print_check_summary():
    pw_mod = pytest.importorskip("playwright.sync_api")

    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, str(REPO_ROOT / "scripts" / "webapp.py"), "--port", str(port)],
        cwd=str(REPO_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        url = None
        assert proc.stdout is not None
        for _ in range(30):
            line = proc.stdout.readline()
            if not line:
                break
            match = re.search(r"(http://127\.0\.0\.1:\d+/\?token=\S+)", line)
            if match:
                url = match.group(1)
                break
        assert url is not None, "webapp did not print startup URL"

        with pw_mod.sync_playwright() as p:
            try:
                browser = p.chromium.launch()
            except Exception as exc:
                pytest.skip(f"Chromium unavailable ({exc}); run .venv/bin/playwright install chromium")

            page = browser.new_page()
            page.route(
                "**/api/run*",
                lambda route: route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps({
                        "summary": "Built box.stl",
                        "files": ["models/box.stl", "models/box.preview.png"],
                        "checks": [
                            {
                                "file": "models/box.stl",
                                "printable": True,
                                "summary": ["Ready to print", "About 5.4 g of PLA, roughly 6 min"],
                                "warnings": [],
                            }
                        ],
                        "log": "",
                    }),
                ),
            )
            page.route(
                "**/api/files/**",
                lambda route: route.fulfill(status=200, content_type="image/png", body=TINY_PNG),
            )

            page.goto(url, wait_until="networkidle")
            page.locator("#catalog .feature").first.click()
            page.locator("#run").click()

            img = page.locator("#files img.preview")
            img.wait_for(state="visible", timeout=5000)
            assert img.evaluate("el => el.complete && el.naturalWidth > 0")

            checks_text = page.locator("#checks").inner_text()
            assert "Ready to print" in checks_text
            assert "About 5.4 g of PLA, roughly 6 min" in checks_text
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
