#!/usr/bin/env python3
"""
Local web app: browser UI + LLM-in-the-loop server.

The server (stdlib http.server, no framework) serves a single-page UI and, per
user request, spawns a headless child LLM (`pi -p --mode json`) which reads the
project files, runs the existing scripts, and returns a structured result.

Security: binds 127.0.0.1 only, and requires a session token (generated at
startup, printed to the console) as a `?token=` query param or `Cookie: token=`.
The child LLM runs with cwd = this repo's root.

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

# Provider/model for the child LLM, inherited from the parent environment.
PROVIDER = os.environ.get("PI_PROVIDER", "deepseek")
MODEL = os.environ.get("PI_MODEL", "deepseek-v4-pro")


def _resolve_pi_executable():
    """Find the `pi` CLI even when it's only on an nvm-managed PATH.

    A background server launched with a plain `python3 scripts/webapp.py`
    doesn't inherit the login shell's nvm PATH additions, so `pi` (installed
    under an nvm node version's bin dir) can be invisible to subprocess.run
    even though it works fine in an interactive terminal.
    """
    found = shutil.which("pi")
    if found:
        return found
    candidates = sorted(
        glob.glob(str(Path.home() / ".nvm" / "versions" / "node" / "*" / "bin" / "pi")),
        reverse=True,
    )
    if candidates:
        return candidates[0]
    return "pi"


PI_EXECUTABLE = _resolve_pi_executable()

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
            self._json(200, {"running": True, "provider": PROVIDER, "model": MODEL})
        elif path == "/api/features":
            try:
                features = json.loads((FEATURES_FILE).read_text())
            except Exception:
                features = {"groups": []}
            self._json(200, features)
        elif path.startswith("/api/files/"):
            rel = path[len("/api/files/"):]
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

        if not feature_id and not prompt:
            self._json(400, {"error": "feature or prompt is required"})
            return

        if feature_id:
            full_prompt = self._structured_prompt(feature_id, params)
        else:
            full_prompt = prompt

        summary, files, log = self._run_child(full_prompt)
        self._json(200, {"summary": summary, "files": files, "log": log})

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
        return "\n".join(parts)

    def _run_child(self, prompt):
        full_prompt = SYSTEM_PROMPT + "\n\nUser request: " + prompt
        cmd = [
            PI_EXECUTABLE,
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
            result = self._parse_json(proc.stdout or "")
            if result:
                return result.get("summary", ""), result.get("files", []), log[-4000:]
            return "(child returned no structured result)", [], log[-4000:]
        except subprocess.TimeoutExpired:
            return "(timed out)", [], "child timed out after 600s"
        except FileNotFoundError:
            return "(pi not found on PATH)", [], "pi executable not found"

    @staticmethod
    def _parse_json(stdout):
        """Extract the final summary/files from the child's `--mode json` stream.

        `pi --mode json` emits JSON Lines (one JSON object per line). The final
        answer lives in the LAST assistant text block, best found in the
        `agent_end` (or `turn_end`/`message_end`) event's messages. We parse
        each line as JSON, collect assistant text blocks, and return the last
        one that carries a `summary` object.
        """
        import json as _json
        candidates = []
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
            # The final message can be under `message` or `messages` (list).
            msgs = []
            if isinstance(ev.get("message"), dict):
                msgs.append(ev["message"])
            if isinstance(ev.get("messages"), list):
                msgs.extend(ev["messages"])
            for m in msgs:
                if not isinstance(m, dict):
                    continue
                if m.get("role") != "assistant":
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
                        text = block.get("text", "")
                        start = text.rfind("{")
                        if start == -1:
                            continue
                        try:
                            obj = _json.loads(text[start:])
                        except _json.JSONDecodeError:
                            continue
                        if isinstance(obj, dict) and "summary" in obj:
                            candidates.append(obj)
        # Return the last candidate found (chronologically final).
        return candidates[-1] if candidates else None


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
