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
import glob
import json
import os
import secrets
import shutil
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
UI_DIR = Path(__file__).resolve().parent / "webapp"
MODELS_DIR = REPO_ROOT / "models"
FEATURES_FILE = UI_DIR / "features.json"

TOKEN = secrets.token_urlsafe(24)

# Default agent (overridable per-request via the UI dropdown).
PROVIDER = os.environ.get("PI_PROVIDER", "deepseek")
MODEL = os.environ.get("PI_MODEL", "deepseek-v4-pro")


def _resolve_executable(name, nvm_glob=None):
    """Find an executable on PATH, with an optional nvm fallback."""
    found = shutil.which(name)
    if found:
        return found
    if nvm_glob:
        candidates = sorted(glob.glob(nvm_glob), reverse=True)
        if candidates:
            return candidates[0]
    return name


# Engine registry: name -> (executable, base argv, parse function).
PI_EXECUTABLE = _resolve_executable(
    "pi", str(Path.home() / ".nvm" / "versions" / "node" / "*" / "bin" / "pi")
)
CLAUDE_EXECUTABLE = _resolve_executable("claude")
AGY_EXECUTABLE = _resolve_executable("agy")

# The engine ids are also surfaced to the UI; each has a human label there.
ENGINES = {
    "pi": PI_EXECUTABLE,
    "claude": CLAUDE_EXECUTABLE,
    "agy": AGY_EXECUTABLE,
}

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
                "engines": [
                    {"id": "pi", "label": "pi (deepseek)", "available": shutil.which(PI_EXECUTABLE) is not None or os.path.exists(PI_EXECUTABLE)},
                    {"id": "claude", "label": "claude", "available": shutil.which(CLAUDE_EXECUTABLE) is not None or os.path.exists(CLAUDE_EXECUTABLE)},
                    {"id": "agy", "label": "agy", "available": shutil.which(AGY_EXECUTABLE) is not None or os.path.exists(AGY_EXECUTABLE)},
                ],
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
            # Resolve against the repo root, but keep everything inside it.
            candidate = (REPO_ROOT / rel).resolve()
            root = REPO_ROOT.resolve()
            if not str(candidate).startswith(str(root)):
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
        if engine not in ENGINES:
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
        """Run a child agent (pi/claude/agy) and return (summary, files, log)."""
        full_prompt = SYSTEM_PROMPT + "\n\nUser request: " + prompt
        executable = ENGINES.get(engine, ENGINES["pi"])
        if engine == "claude":
            cmd = [
                executable, "-p", "--output-format", "json",
                "--dangerously-skip-permissions", full_prompt,
            ]
        elif engine == "agy":
            # agy requires the prompt attached to -p=...
            cmd = [
                executable, "-p=" + full_prompt, "--output-format", "json",
                "--dangerously-skip-permissions",
            ]
        else:  # pi
            cmd = [
                executable,
                "--provider", PROVIDER,
                "--model", MODEL,
                "--mode", "json",
                "-p",
                "--no-approve",
                "--session-id", "webapp-shared",
                "--", full_prompt,
            ]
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
            result = self._parse_json(proc.stdout or "", engine)
            if result:
                return result.get("summary", ""), result.get("files", []), log[-4000:]
            return "(child returned no structured result)", [], log[-4000:]
        except subprocess.TimeoutExpired:
            return "(timed out)", [], "child timed out after 600s"
        except FileNotFoundError:
            return f"({engine} not found on PATH)", [], f"{engine} executable not found"

    @staticmethod
    def _parse_json(stdout, engine="pi"):
        """Extract the final summary/files from a child agent's JSON output.

        Each engine has a different convention:
          - pi:     JSON Lines; final answer = last assistant text block
                    carrying a `summary` object.
          - claude: a single JSON ARRAY; final answer = last element's
                    `result` (a JSON-encoded string).
          - agy:    a single JSON object with `response` (a JSON string).

        We normalize all three into a `{summary, files}` dict.
        """
        import json as _json

        def from_text(text):
            """Pull a {summary,files} object from a raw string (with or without
            surrounding prose, markdown fences, or JSON-encoding)."""
            if not isinstance(text, str):
                return None
            # Strip markdown code fences (```json ... ```) and trim whitespace.
            stripped = text.strip()
            # remove a leading ```json or ``` fence
            for fence in ("```json", "```"):
                if stripped.startswith(fence):
                    stripped = stripped[len(fence):].lstrip("\n")
                    break
            if stripped.endswith("```"):
                stripped = stripped[:-3].rstrip()
            # Directly parse if the text is itself a JSON object.
            try:
                obj = _json.loads(stripped)
                if isinstance(obj, dict) and "summary" in obj:
                    return obj
            except _json.JSONDecodeError:
                pass
            # Otherwise find the last '{' ... '}' substring.
            start = stripped.rfind("{")
            if start == -1:
                return None
            try:
                obj = _json.loads(stripped[start:])
            except _json.JSONDecodeError:
                return None
            if isinstance(obj, dict) and "summary" in obj:
                return obj
            return None

        # --- agy: single object -------------------------------------------------
        if engine == "agy":
            try:
                obj = _json.loads(stdout)
            except _json.JSONDecodeError:
                obj = None
            if isinstance(obj, dict):
                return from_text(obj.get("response")) or from_text(stdout)
            return from_text(stdout)

        # --- claude: single JSON array -----------------------------------------
        candidates = []
        if engine == "claude":
            try:
                doc = _json.loads(stdout)
            except _json.JSONDecodeError:
                doc = None
            if isinstance(doc, list):
                for ev in reversed(doc):
                    if isinstance(ev, dict) and ev.get("type") == "result":
                        r = from_text(ev.get("result"))
                        if r:
                            candidates.append(r)
                        break
            if candidates:
                return candidates[-1]
            return from_text(stdout)

        # --- pi (and fallback): JSON Lines --------------------------------------
        for line in stdout.splitlines():
            line = line.strip()
            if not line or line[0] != "{":
                continue
            try:
                ev = _json.loads(line)
            except _json.JSONDecodeError:
                continue
            if not isinstance(ev, dict):
                continue
            msgs = []
            if isinstance(ev.get("message"), dict):
                msgs.append(ev["message"])
            if isinstance(ev.get("messages"), list):
                msgs.extend(ev["messages"])
            for m in msgs:
                if not isinstance(m, dict) or m.get("role") != "assistant":
                    continue
                content = m.get("content")
                if isinstance(content, str):
                    blocks = [{"type": "text", "text": content}]
                elif isinstance(content, list):
                    blocks = content
                else:
                    continue
                for block in blocks:
                    if isinstance(block, dict) and block.get("type") == "text":
                        r = from_text(block.get("text", ""))
                        if r:
                            candidates.append(r)
        if candidates:
            return candidates[-1]
        return from_text(stdout)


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
