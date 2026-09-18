"""Configuration storage and execution for API-based AI backends (Anthropic
native API, or any OpenAI-compatible chat-completions endpoint) as an
alternative to a locally installed CLI harness (scripts/webapp_harnesses.py).
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import List, Optional, Tuple

from scripts.webapp_harnesses import from_text
from scripts.webapp_paths import resolve_repo_path

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
BACKENDS_FILE = CONFIG_DIR / "ai-backends.json"

VALID_TYPES = {"anthropic", "openai-compatible"}


def load_backends() -> List[dict]:
    """Return the list of configured API backends, creating an empty config
    file on first read if none exists. Malformed entries are dropped rather
    than raised, since this file is hand-edited or UI-edited local state."""
    if not BACKENDS_FILE.exists():
        save_backends([])
        return []
    try:
        data = json.loads(BACKENDS_FILE.read_text())
    except (json.JSONDecodeError, OSError):
        return []
    if not isinstance(data, list):
        return []
    return [b for b in data if isinstance(b, dict) and b.get("type") in VALID_TYPES]


def save_backends(backends: List[dict]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    BACKENDS_FILE.write_text(json.dumps(backends, indent=2))
    os.chmod(BACKENDS_FILE, stat.S_IRUSR | stat.S_IWUSR)


def list_backends_redacted() -> List[dict]:
    """Same as load_backends() but with api_key replaced by a boolean flag —
    stored keys are never sent back to the browser."""
    redacted = []
    for b in load_backends():
        entry = {k: v for k, v in b.items() if k != "api_key"}
        entry["configured"] = bool(b.get("api_key"))
        redacted.append(entry)
    return redacted


def get_backend(backend_id: str) -> Optional[dict]:
    for b in load_backends():
        if b.get("id") == backend_id:
            return b
    return None


def upsert_backend(backend: dict) -> List[dict]:
    """Add or replace (by id) a backend config, then persist and return the
    redacted list."""
    existing = [b for b in load_backends() if b.get("id") != backend["id"]]
    existing.append(backend)
    save_backends(existing)
    return list_backends_redacted()


def delete_backend(backend_id: str) -> List[dict]:
    remaining = [b for b in load_backends() if b.get("id") != backend_id]
    save_backends(remaining)
    return list_backends_redacted()


MAX_TOOL_ITERATIONS = 15
BASH_TIMEOUT_SECONDS = 120

# Indirection point so tests can stub the network call without touching
# urllib directly.
def _post_json(url: str, headers: dict, payload: dict) -> dict:
    body = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode())


def _tool_bash_execute(command: str, repo_root: Path) -> str:
    try:
        proc = subprocess.run(
            command, shell=True, cwd=str(repo_root), capture_output=True,
            text=True, timeout=BASH_TIMEOUT_SECONDS,
        )
        return (proc.stdout or "") + (proc.stderr or "")
    except subprocess.TimeoutExpired:
        return f"error: command timed out after {BASH_TIMEOUT_SECONDS}s"


def _tool_read_file(rel_path: str, repo_root: Path) -> str:
    candidate = resolve_repo_path(repo_root, rel_path)
    if candidate is None:
        return "error: path escapes repo root"
    if not candidate.exists() or not candidate.is_file():
        return "error: file not found"
    try:
        return candidate.read_text()
    except UnicodeDecodeError:
        return "error: file is not text"


def _tool_write_file(rel_path: str, content: str, repo_root: Path) -> str:
    candidate = resolve_repo_path(repo_root, rel_path)
    if candidate is None:
        return "error: path escapes repo root"
    candidate.parent.mkdir(parents=True, exist_ok=True)
    candidate.write_text(content)
    return "ok"


def _execute_tool(name: str, tool_input: dict, repo_root: Path) -> str:
    if name == "bash_execute":
        return _tool_bash_execute(tool_input.get("command", ""), repo_root)
    if name == "read_file":
        return _tool_read_file(tool_input.get("path", ""), repo_root)
    if name == "write_file":
        return _tool_write_file(tool_input.get("path", ""), tool_input.get("content", ""), repo_root)
    return f"error: unknown tool {name}"


def _anthropic_tool_schema() -> List[dict]:
    return [
        {
            "name": "bash_execute",
            "description": "Run a shell command in the repo root.",
            "input_schema": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        },
        {
            "name": "read_file",
            "description": "Read a text file, path relative to the repo root.",
            "input_schema": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
        {
            "name": "write_file",
            "description": "Write a text file, path relative to the repo root.",
            "input_schema": {
                "type": "object",
                "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                "required": ["path", "content"],
            },
        },
    ]


def _openai_tool_schema() -> List[dict]:
    return [
        {"type": "function", "function": {
            "name": "bash_execute",
            "description": "Run a shell command in the repo root.",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        }},
        {"type": "function", "function": {
            "name": "read_file",
            "description": "Read a text file, path relative to the repo root.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        }},
        {"type": "function", "function": {
            "name": "write_file",
            "description": "Write a text file, path relative to the repo root.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                "required": ["path", "content"],
            },
        }},
    ]


def _run_anthropic_loop(backend: dict, system_prompt: str, prompt: str, repo_root: Path) -> Tuple[str, List[str], str]:
    messages = [{"role": "user", "content": prompt}]
    log_parts = []
    for _ in range(MAX_TOOL_ITERATIONS):
        payload = {
            "model": backend.get("model", "claude-sonnet-5"),
            "max_tokens": 4096,
            "system": system_prompt,
            "messages": messages,
            "tools": _anthropic_tool_schema(),
        }
        headers = {
            "x-api-key": backend["api_key"],
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        try:
            response = _post_json("https://api.anthropic.com/v1/messages", headers, payload)
        except (urllib.error.URLError, urllib.error.HTTPError) as exc:
            return f"(API request failed: {exc})", [], "\n".join(log_parts)
        log_parts.append(json.dumps(response)[:1000])
        content = response.get("content", [])
        messages.append({"role": "assistant", "content": content})
        tool_uses = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]
        if not tool_uses:
            text = "".join(
                b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"
            )
            result = from_text(text)
            if result:
                return result.get("summary", ""), result.get("files", []), "\n".join(log_parts)
            return "(no structured result from API backend)", [], "\n".join(log_parts)
        tool_results = []
        for tu in tool_uses:
            output = _execute_tool(tu.get("name", ""), tu.get("input", {}), repo_root)
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": tu.get("id"),
                "content": output,
            })
        messages.append({"role": "user", "content": tool_results})
    return f"(no structured result after {MAX_TOOL_ITERATIONS} tool iterations)", [], "\n".join(log_parts)


def _run_openai_compatible_loop(backend: dict, system_prompt: str, prompt: str, repo_root: Path) -> Tuple[str, List[str], str]:
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt},
    ]
    log_parts = []
    base_url = backend.get("base_url", "").rstrip("/")
    for _ in range(MAX_TOOL_ITERATIONS):
        payload = {
            "model": backend.get("model", ""),
            "messages": messages,
            "tools": _openai_tool_schema(),
        }
        headers = {
            "Authorization": f"Bearer {backend['api_key']}",
            "content-type": "application/json",
        }
        try:
            response = _post_json(f"{base_url}/chat/completions", headers, payload)
        except (urllib.error.URLError, urllib.error.HTTPError) as exc:
            return f"(API request failed: {exc})", [], "\n".join(log_parts)
        log_parts.append(json.dumps(response)[:1000])
        choice = (response.get("choices") or [{}])[0]
        message = choice.get("message", {})
        messages.append(message)
        tool_calls = message.get("tool_calls") or []
        if not tool_calls:
            text = message.get("content") or ""
            result = from_text(text)
            if result:
                return result.get("summary", ""), result.get("files", []), "\n".join(log_parts)
            return "(no structured result from API backend)", [], "\n".join(log_parts)
        for call in tool_calls:
            fn = call.get("function", {})
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            output = _execute_tool(fn.get("name", ""), args, repo_root)
            messages.append({
                "role": "tool",
                "tool_call_id": call.get("id"),
                "content": output,
            })
    return f"(no structured result after {MAX_TOOL_ITERATIONS} tool iterations)", [], "\n".join(log_parts)


def run_api_backend(backend: dict, system_prompt: str, prompt: str, repo_root: Path) -> Tuple[str, List[str], str]:
    if backend.get("type") == "anthropic":
        return _run_anthropic_loop(backend, system_prompt, prompt, repo_root)
    if backend.get("type") == "openai-compatible":
        return _run_openai_compatible_loop(backend, system_prompt, prompt, repo_root)
    return f"(unsupported backend type: {backend.get('type')})", [], ""
