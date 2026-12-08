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
import base64
import json
import os
import secrets
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import webapp_api_backends  # noqa: E402
from scripts import webapp_harnesses  # noqa: E402
from scripts import webapp_paths  # noqa: E402
from scripts import webapp_previews  # noqa: E402
from scripts import webapp_printer_profiles  # noqa: E402
from scripts.print_check import service as print_check_service  # noqa: E402

UI_DIR = Path(__file__).resolve().parent / "webapp"
MODELS_DIR = REPO_ROOT / "models"
FEATURES_FILE = UI_DIR / "features.json"

TOKEN = secrets.token_urlsafe(24)

PROVIDER = webapp_harnesses.PI_PROVIDER
MODEL = webapp_harnesses.PI_MODEL

ALLOWED_UPLOAD_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".stl", ".obj")

SYSTEM_PROMPT = (
    "You are the backend of a local 3D printing assistant web app. "
    "You have Bash/Read/Write/Edit access inside the repo. Execute the user's "
    "request using the existing scripts under scripts/ and commands under "
    ".claude/commands/, reading data/ fresh. Then reply with a single JSON "
    'object: {"summary": "<plain-language result>", "files": ["<repo-relative paths>"]}. '
    "The `files` array must contain paths RELATIVE to the repo root "
    '(e.g. "models/foo.stl" or "data/bar.json"), not absolute paths. '
    "Do not output anything other than that JSON object at the end."
)

PRINTER_LOOKUP_PROMPT_TEMPLATE = (
    'Research the 3D printer described as: "{query}". Look up its specs — do not modify or '
    "create any files for this request (`files` must be an empty list). "
    "Your `summary` value must be a JSON-encoded object AS A STRING with exactly these keys: "
    'printer (full name), build_volume (e.g. "220 x 220 x 250 mm"), nozzle_size (e.g. "0.4mm"), '
    'nozzle_type (e.g. "Brass" or "Hardened steel"), '
    "materials (comma-separated common materials), slicer (a commonly used slicer for it, or empty "
    "if none is standard), notes (any caveats). If you cannot find reliable specs for a field, "
    "leave it an empty string and explain why in notes rather than guessing a number. "
    "Example summary value (as a string): "
    '"{{\\"printer\\": \\"Creality Ender 3 V2\\", \\"build_volume\\": \\"220 x 220 x 250 mm\\", '
    '\\"nozzle_size\\": \\"0.4mm\\", \\"nozzle_type\\": \\"Brass\\", \\"materials\\": \\"PLA, PETG, TPU\\", '
    '\\"slicer\\": \\"Cura or PrusaSlicer\\", \\"notes\\": \\"\\"}}"'
)

GET_ROUTES = {
    "/": "_handle_index",
    "/index.html": "_handle_index",
    "/api/status": "_handle_status",
    "/api/backends/config": "_handle_backends_config_get",
    "/api/printer-profiles": "_handle_printer_profiles_get",
    "/api/features": "_handle_features_get",
}

POST_ROUTES = {
    "/api/upload": "_handle_upload",
    "/api/backends/config": "_handle_backend_config_post",
    "/api/printer-profiles": "_handle_printer_profile_post",
    "/api/printer-profiles/activate": "_handle_printer_profile_activate",
    "/api/printer-profiles/lookup": "_handle_printer_profile_lookup",
    "/api/run": "_handle_run",
}


def _find_feature(feature_id: str):
    label, notes = feature_id, ""
    try:
        catalog = json.loads(FEATURES_FILE.read_text())
    except Exception:
        return label, notes
    for group in catalog.get("groups", []):
        for feature in group.get("features", []):
            if feature["id"] == feature_id:
                return feature["label"], feature.get("notes", "")
    return label, notes


def _format_prompt(label: str, notes: str, params: dict, feature_id: str) -> str:
    parts = [f"Run the feature: {label} (command /{feature_id})."]
    if params:
        parts.append("Parameters provided by the user:")
        parts.extend(f"  - {k}: {v}" for k, v in params.items() if v not in (None, ""))
    if notes:
        parts.append(f"Notes: {notes}")
    if feature_id == "map":
        parts.append(
            "If the location parameter is a Google Maps URL (contains "
            "google.com/maps or maps.google.com), run scripts/osm_map.py with "
            '--maps-url "<url>" instead of --location. Otherwise use '
            "--location for a place name or --bbox for S,W,N,E."
        )
    return "\n".join(parts)


def _print_check_service():
    return print_check_service.default_service(REPO_ROOT)


class Handler(BaseHTTPRequestHandler):
    server_version = "3dp-webapp/1.0"

    def _authed(self):
        qs = self.path.split("?", 1)[1] if "?" in self.path else ""
        params = dict(p.split("=", 1) for p in qs.split("&") if "=" in p)
        token = params.get("token")
        if not token:
            token = self.headers.get("Cookie", "").replace("token=", "").strip()
        return token == TOKEN

    def _send_bytes(self, code, content_type, data):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj):
        self._send_bytes(code, "application/json", json.dumps(obj).encode())

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length", 0))
        try:
            return json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._json(400, {"error": "invalid JSON"})
            return None

    def _dispatch_table(self, routes):
        if not self._authed():
            self._json(403, {"error": "unauthorized"})
            return None
        path = self.path.split("?", 1)[0]
        method_name = routes.get(path)
        if method_name:
            getattr(self, method_name)()
            return None
        return path

    def do_GET(self):
        path = self._dispatch_table(GET_ROUTES)
        if path is None:
            return
        if path.startswith("/api/files/"):
            self._handle_file_get(path[len("/api/files/"):])
            return
        self._json(404, {"error": "not found"})

    def do_POST(self):
        path = self._dispatch_table(POST_ROUTES)
        if path is not None:
            self._json(404, {"error": "not found"})

    def do_DELETE(self):
        if not self._authed():
            self._json(403, {"error": "unauthorized"})
            return
        path = self.path.split("?", 1)[0]
        if path not in ("/api/backends/config", "/api/printer-profiles"):
            self._json(404, {"error": "not found"})
            return
        qs = self.path.split("?", 1)[1] if "?" in self.path else ""
        params = dict(p.split("=", 1) for p in qs.split("&") if "=" in p)
        item_id = unquote(params.get("id", ""))
        if not item_id:
            self._json(400, {"error": "id is required"})
            return
        if path == "/api/backends/config":
            remaining = webapp_api_backends.delete_backend(item_id)
            self._json(200, {"backends": remaining})
            return
        remaining = webapp_printer_profiles.delete_profile(item_id)
        self._json(200, {"profiles": remaining, "active_id": webapp_printer_profiles.get_active_id()})

    def _handle_index(self):
        self._send_bytes(200, "text/html", (UI_DIR / "index.html").read_bytes())

    def _handle_status(self):
        harness_list = [
            {"id": h["id"], "label": h["label"], "type": "harness", "available": h["available"]}
            for h in webapp_harnesses.discover_harnesses()
        ]
        api_list = [
            {"id": b["id"], "label": b.get("label", b["id"]), "type": "api", "available": True}
            for b in webapp_api_backends.list_backends_redacted()
        ]
        self._json(200, {
            "running": True,
            "provider": PROVIDER,
            "model": MODEL,
            "engines": webapp_harnesses.discover_harnesses(),
            "backends": harness_list + api_list,
        })

    def _handle_backends_config_get(self):
        self._json(200, {"backends": webapp_api_backends.list_backends_redacted()})

    def _handle_printer_profiles_get(self):
        self._json(200, {
            "profiles": webapp_printer_profiles.load_profiles(),
            "active_id": webapp_printer_profiles.get_active_id(),
        })

    def _handle_features_get(self):
        try:
            features = json.loads(FEATURES_FILE.read_text())
        except Exception:
            features = {"groups": []}
        self._json(200, features)

    def _handle_file_get(self, raw_rel):
        rel = unquote(raw_rel)
        candidate = webapp_paths.resolve_repo_path(REPO_ROOT, rel)
        if candidate is None:
            self._json(403, {"error": "path traversal"})
            return
        if not candidate.exists() or not candidate.is_file():
            self._json(404, {"error": "not found"})
            return
        ct = "image/png" if candidate.suffix == ".png" else "application/octet-stream"
        self._send_bytes(200, ct, candidate.read_bytes())

    def _handle_run(self):
        body = self._read_json_body()
        if body is None:
            return
        feature_id = body.get("feature")
        params = body.get("params") or {}
        prompt = (body.get("prompt") or "").strip()
        if not feature_id and not prompt:
            self._json(400, {"error": "feature or prompt is required"})
            return
        backend_id = body.get("backend") or body.get("engine") or "pi"
        if not (webapp_harnesses.get_harness(backend_id) or webapp_api_backends.get_backend(backend_id)):
            backend_id = "pi"
        full_prompt = self._structured_prompt(feature_id, params) if feature_id else prompt
        summary, files, log = self._run_child(full_prompt, backend_id)
        files, checks = webapp_previews.augment(REPO_ROOT, files, _print_check_service())
        self._json(200, {"summary": summary, "files": files, "checks": checks, "log": log})

    def _handle_upload(self):
        """Save a base64-encoded image to models/uploads and return its path."""
        body = self._read_json_body()
        if body is None:
            return
        data_b64 = body.get("data") or ""
        if "," in data_b64:
            data_b64 = data_b64.split(",", 1)[1]
        try:
            raw = base64.b64decode(data_b64)
        except Exception:
            self._json(400, {"error": "invalid base64"})
            return
        ext = Path(body.get("filename") or "paste.png").suffix.lower()
        if ext not in ALLOWED_UPLOAD_EXTS:
            ext = ".png"
        uploads = MODELS_DIR / "uploads"
        uploads.mkdir(parents=True, exist_ok=True)
        safe_name = f"{int(time.time())}-{secrets.token_hex(4)}{ext}"
        (uploads / safe_name).write_bytes(raw)
        self._json(200, {"path": f"models/uploads/{safe_name}"})

    def _handle_backend_config_post(self):
        body = self._read_json_body()
        if body is None:
            return
        backend_type = body.get("type")
        if backend_type not in webapp_api_backends.VALID_TYPES:
            self._json(400, {"error": f"type must be one of {sorted(webapp_api_backends.VALID_TYPES)}"})
            return
        if not body.get("api_key"):
            self._json(400, {"error": "api_key is required"})
            return
        if not body.get("model"):
            self._json(400, {"error": "model is required"})
            return
        if backend_type == "openai-compatible" and not body.get("base_url"):
            self._json(400, {"error": "base_url is required for openai-compatible backends"})
            return
        label = body.get("label") or backend_type
        backend_id = body.get("id") or f"{label.lower().replace(' ', '-')}-{secrets.token_hex(3)}"
        backend = {
            "id": backend_id,
            "type": backend_type,
            "label": label,
            "model": body.get("model", ""),
            "api_key": body["api_key"],
        }
        if backend_type == "openai-compatible":
            backend["base_url"] = body.get("base_url", "")
        self._json(200, {"backends": webapp_api_backends.upsert_backend(backend)})

    def _handle_printer_profile_post(self):
        body = self._read_json_body()
        if body is None:
            return
        label = (body.get("label") or "").strip()
        if not label:
            self._json(400, {"error": "label is required"})
            return
        profile_id = body.get("id") or f"{label.lower().replace(' ', '-')}-{secrets.token_hex(3)}"
        profile = {"id": profile_id, "label": label}
        for field in webapp_printer_profiles.FIELDS:
            profile[field] = body.get(field, "")
        profiles = webapp_printer_profiles.upsert_profile(profile)
        if webapp_printer_profiles.get_active_id() == profile_id:
            webapp_printer_profiles.activate_profile(profile_id)
        self._json(200, {"profiles": profiles, "active_id": webapp_printer_profiles.get_active_id()})

    def _handle_printer_profile_activate(self):
        body = self._read_json_body()
        if body is None:
            return
        profile_id = body.get("id")
        if not profile_id:
            self._json(400, {"error": "id is required"})
            return
        if webapp_printer_profiles.activate_profile(profile_id) is None:
            self._json(404, {"error": "no such profile"})
            return
        self._json(200, {
            "profiles": webapp_printer_profiles.load_profiles(),
            "active_id": webapp_printer_profiles.get_active_id(),
        })

    def _handle_printer_profile_lookup(self):
        """Ask the currently selected agent to research a printer's specs."""
        body = self._read_json_body()
        if body is None:
            return
        query = (body.get("query") or "").strip()
        if not query:
            self._json(400, {"error": "query is required"})
            return
        summary, _files, log = self._run_child(
            PRINTER_LOOKUP_PROMPT_TEMPLATE.format(query=query),
            body.get("backend") or "pi",
        )
        try:
            fields = json.loads(summary)
        except (json.JSONDecodeError, TypeError):
            fields = None
        if not isinstance(fields, dict):
            self._json(200, {"draft": None, "error": summary, "log": log[-2000:]})
            return
        draft = {field: fields.get(field, "") for field in webapp_printer_profiles.FIELDS}
        self._json(200, {"draft": draft})

    def _structured_prompt(self, feature_id, params):
        """Build a precise child-LLM prompt from a feature id + params."""
        label, notes = _find_feature(feature_id)
        return _format_prompt(label, notes, params, feature_id)

    def _run_child(self, prompt, backend_id="pi"):
        """Run either a local CLI harness or a configured API backend and
        return (summary, files, log)."""
        harness = webapp_harnesses.get_harness(backend_id)
        if harness:
            return self._run_harness(harness, prompt)
        backend = webapp_api_backends.get_backend(backend_id)
        if backend:
            return webapp_api_backends.run_api_backend(backend, SYSTEM_PROMPT, prompt, REPO_ROOT)
        return f"(unknown backend: {backend_id})", [], ""

    def _run_harness(self, harness, prompt):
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
