#!/usr/bin/env python3
"""
Local web app: browser UI + LLM-in-the-loop server.

The server (stdlib http.server, no framework) serves a single-page UI and, per
user request, spawns a headless child agent (pi, claude, or agy — selectable in
the UI) which reads the project files, runs the existing scripts, and returns a
structured result.

Security: binds 127.0.0.1 only, and requires a session token (generated at
startup, printed to the console) as a `?token=` query param or `Cookie: token=`.
The child agent runs with cwd = this repo's root.

Usage:
    python3 scripts/webapp.py [--port 8799]

Dependencies: Python stdlib only (http.server, subprocess, json, secrets).
"""

import argparse
import json
import os
import secrets
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import webapp_paths
from scripts import webapp_harnesses

UI_DIR = Path(__file__).resolve().parent / "webapp"
MODELS_DIR = REPO_ROOT / "models"
FEATURES_FILE = UI_DIR / "features.json"

TOKEN = secrets.token_urlsafe(24)

PROVIDER = webapp_harnesses.PI_PROVIDER
MODEL = webapp_harnesses.PI_MODEL

SYSTEM_PROMPT = (
    "You are the backend of a local 3D printing assistant web app. "
    "You have Bash/Read/Write/Edit access inside the repo. Execute the user's "
    "request using the existing scripts under scripts/ and commands under "
    ".claude/commands/, reading data/ fresh. Then reply with a single JSON "
    'object: {"summary": "<plain-language result>", "files": ["<repo-relative paths>"]}. '
    "The `files` array must contain paths RELATIVE to the repo root "
    "(e.g. \"models/foo.stl\" or \"data/bar.json\"), not absolute paths. "
    "Do not output anything other than that JSON object at the end."
)


class Handler(BaseHTTPRequestHandler):
    server_version = "3dp-webapp/1.0"

    def _authed(self):
        qs = self.path.split("?", 1)[1] if "?" in self.path else ""
        params = dict(p.split("=", 1) for p in qs.split("&") if "=" in p)
        token = params.get("token")
        if not token:
            token = self.headers.get("Cookie", "").replace("token=", "").strip()
        return token == TOKEN

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._authed():
            self._json(403, {"error": "unauthorized"})
            return
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            html = (UI_DIR / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
        elif path == "/api/status":
            self._json(200, {
                "running": True,
                "provider": PROVIDER,
                "model": MODEL,
                "engines": webapp_harnesses.discover_harnesses(),
            })
        elif path == "/api/features":
            try:
                features = json.loads((FEATURES_FILE).read_text())
            except Exception:
                features = {"groups": []}
            self._json(200, features)
        elif path.startswith("/api/files/"):
            # URL-decode the path segment (the UI sends encodeURIComponent,
            # which escapes '/' as %2F).
            from urllib.parse import unquote
            rel = unquote(path[len("/api/files/"):])
            # The child reports repo-relative paths (e.g. models/foo.stl).
            candidate = webapp_paths.resolve_repo_path(REPO_ROOT, rel)
            if candidate is None:
                self._json(403, {"error": "path traversal"})
                return
            if not candidate.exists() or not candidate.is_file():
                self._json(404, {"error": "not found"})
                return
            data = candidate.read_bytes()
            ct = "image/png" if candidate.suffix == ".png" else "application/octet-stream"
            self.send_response(200)
            self.send_header("Content-Type", ct)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if not self._authed():
            self._json(403, {"error": "unauthorized"})
            return
        path = self.path.split("?", 1)[0]

        # --- /api/upload: save a pasted/dropped image -----------------------
        if path == "/api/upload":
            self._handle_upload()
            return

        if path != "/api/run":
            self._json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")

        # Accept two shapes:
        #   {"prompt": "..."}  — free-form text (legacy)
        #   {"feature": "<id>", "params": {...}}  — guided feature + structured data
        feature_id = body.get("feature")
        params = body.get("params") or {}
        prompt = (body.get("prompt") or "").strip()
        engine = body.get("engine") or "pi"
        if not webapp_harnesses.get_harness(engine):
            engine = "pi"

        if not feature_id and not prompt:
            self._json(400, {"error": "feature or prompt is required"})
            return

        if feature_id:
            full_prompt = self._structured_prompt(feature_id, params)
        else:
            full_prompt = prompt

        summary, files, log = self._run_child(full_prompt, engine)
        self._json(200, {"summary": summary, "files": files, "log": log})

    def _handle_upload(self):
        """Save a base64-encoded image to models/uploads and return its path."""
        import base64
        import mimetypes
        length = int(self.headers.get("Content-Length", 0))
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._json(400, {"error": "invalid JSON"})
            return
        data_b64 = body.get("data") or ""
        filename = body.get("filename") or "paste.png"
        # strip a data: URL prefix if present
        if "," in data_b64:
            data_b64 = data_b64.split(",", 1)[1]
        try:
            raw = base64.b64decode(data_b64)
        except Exception:
            self._json(400, {"error": "invalid base64"})
            return
        uploads = MODELS_DIR / "uploads"
        uploads.mkdir(parents=True, exist_ok=True)
        # derive a safe extension from the filename
        ext = Path(filename).suffix.lower()
        if ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".stl", ".obj"):
            ext = ".png"
        import time
        safe_name = f"{int(time.time())}-{secrets.token_hex(4)}{ext}"
        out = uploads / safe_name
        out.write_bytes(raw)
        rel = f"models/uploads/{safe_name}"
        self._json(200, {"path": rel})

    def _structured_prompt(self, feature_id, params):
        """Build a precise child-LLM prompt from a feature id + params."""
        # Find the feature's label/description in the catalog.
        label = feature_id
        notes = ""
        try:
            catalog = json.loads(FEATURES_FILE.read_text())
            for g in catalog.get("groups", []):
                for f in g.get("features", []):
                    if f["id"] == feature_id:
                        label = f["label"]
                        notes = f.get("notes", "")
        except Exception:
            pass
        parts = [f"Run the feature: {label} (command /{feature_id})."]
        if params:
            parts.append("Parameters provided by the user:")
            for k, v in params.items():
                if v not in (None, ""):
                    parts.append(f"  - {k}: {v}")
        if notes:
            parts.append(f"Notes: {notes}")
        if feature_id == "map":
            parts.append(
                "If the location parameter is a Google Maps URL (contains "
                "google.com/maps or maps.google.com), run scripts/osm_map.py with "
                "--maps-url \"<url>\" instead of --location. Otherwise use "
                "--location for a place name or --bbox for S,W,N,E."
            )
        return "\n".join(parts)

    def _run_child(self, prompt, engine="pi"):
        """Run a local CLI harness and return (summary, files, log)."""
        harness = webapp_harnesses.get_harness(engine) or webapp_harnesses.get_harness("pi")
        full_prompt = SYSTEM_PROMPT + "\n\nUser request: " + prompt
        cmd = harness.build_cmd(harness.executable, full_prompt)
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                timeout=600,
                env={**os.environ, "PI_CODING_AGENT": "true"},
            )
            log = (proc.stdout or "") + "\n" + (proc.stderr or "")
            result = harness.parse_output(proc.stdout or "")
            if result:
                return result.get("summary", ""), result.get("files", []), log[-4000:]
            return "(child returned no structured result)", [], log[-4000:]
        except subprocess.TimeoutExpired:
            return "(timed out)", [], "child timed out after 600s"
        except FileNotFoundError:
            return f"({harness.id} not found on PATH)", [], f"{harness.id} executable not found"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8799)
    args = ap.parse_args()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}/?token={TOKEN}"
    print(f"3D printing web app running at: {url}", flush=True)
    print(f"Session token: {TOKEN}", flush=True)
    print(f"Child LLM: {PROVIDER}/{MODEL}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
