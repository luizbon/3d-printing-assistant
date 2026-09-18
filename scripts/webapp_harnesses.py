"""Registry of local AI CLI harnesses (pi, claude, agy, cursor-agent) that
scripts/webapp.py can drive as a child agent. Each harness knows how to
detect its own executable, build its subprocess argv, and parse its own
stdout convention into {"summary": str, "files": [str]}.

Adding a new harness means adding one more Harness entry to HARNESSES — no
other file needs to change.
"""

from __future__ import annotations

import glob
import json as _json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional


def from_text(text) -> Optional[dict]:
    """Pull a {summary,files} object from a raw string (with or without
    surrounding prose, markdown fences, or JSON-encoding)."""
    if not isinstance(text, str):
        return None
    stripped = text.strip()
    for fence in ("```json", "```"):
        if stripped.startswith(fence):
            stripped = stripped[len(fence):].lstrip("\n")
            break
    if stripped.endswith("```"):
        stripped = stripped[:-3].rstrip()
    try:
        obj = _json.loads(stripped)
        if isinstance(obj, dict) and "summary" in obj:
            return obj
    except _json.JSONDecodeError:
        pass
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


def _resolve_executable(name: str, nvm_glob: Optional[str] = None) -> str:
    """Find an executable on PATH, with an optional nvm fallback."""
    found = shutil.which(name)
    if found:
        return found
    if nvm_glob:
        candidates = sorted(glob.glob(nvm_glob), reverse=True)
        if candidates:
            return candidates[0]
    return name


def _is_available(executable: str) -> bool:
    return shutil.which(executable) is not None or os.path.exists(executable)


PI_PROVIDER = os.environ.get("PI_PROVIDER", "deepseek")
PI_MODEL = os.environ.get("PI_MODEL", "deepseek-v4-pro")

_PI_EXECUTABLE = _resolve_executable(
    "pi", str(Path.home() / ".nvm" / "versions" / "node" / "*" / "bin" / "pi")
)
_CLAUDE_EXECUTABLE = _resolve_executable("claude")
_AGY_EXECUTABLE = _resolve_executable("agy")
_CURSOR_AGENT_EXECUTABLE = _resolve_executable("cursor-agent")


def _pi_build_cmd(executable: str, full_prompt: str) -> List[str]:
    return [
        executable,
        "--provider", PI_PROVIDER,
        "--model", PI_MODEL,
        "--mode", "json",
        "-p",
        "--no-approve",
        "--session-id", "webapp-shared",
        "--", full_prompt,
    ]


def _claude_build_cmd(executable: str, full_prompt: str) -> List[str]:
    return [
        executable, "-p", "--output-format", "json",
        "--dangerously-skip-permissions", full_prompt,
    ]


def _agy_build_cmd(executable: str, full_prompt: str) -> List[str]:
    return [
        executable, "-p=" + full_prompt, "--output-format", "json",
        "--dangerously-skip-permissions",
    ]


def _cursor_agent_build_cmd(executable: str, full_prompt: str) -> List[str]:
    # Plain text output (no --output-format flag) rather than cursor-agent's
    # own --output-format json: its exact JSON envelope is undocumented and
    # unverified in this environment (no live auth available), whereas the
    # model's final reply — which our own SYSTEM_PROMPT already asks to end
    # with a {"summary", "files"} JSON blob — flows straight to stdout as
    # text, extractable with the same from_text() every other harness uses.
    return [
        executable, "-p", "--force", "--trust", full_prompt,
    ]


def _pi_parse_output(stdout: str) -> Optional[dict]:
    """pi: JSON Lines; final answer = last assistant text block carrying a
    `summary` object."""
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


def _claude_parse_output(stdout: str) -> Optional[dict]:
    """claude: a single JSON ARRAY; final answer = last element's `result`
    (a JSON-encoded string)."""
    candidates = []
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


def _agy_parse_output(stdout: str) -> Optional[dict]:
    """agy: a single JSON object with `response` (a JSON string)."""
    try:
        obj = _json.loads(stdout)
    except _json.JSONDecodeError:
        obj = None
    if isinstance(obj, dict):
        return from_text(obj.get("response")) or from_text(stdout)
    return from_text(stdout)


def _cursor_agent_parse_output(stdout: str) -> Optional[dict]:
    """cursor-agent: plain text reply on stdout (no wrapping envelope)."""
    return from_text(stdout)


@dataclass(frozen=True)
class Harness:
    id: str
    label: str
    executable: str
    build_cmd: Callable[[str, str], List[str]]
    parse_output: Callable[[str], Optional[dict]]

    @property
    def available(self) -> bool:
        return _is_available(self.executable)


HARNESSES: List[Harness] = [
    Harness("pi", "pi (deepseek)", _PI_EXECUTABLE, _pi_build_cmd, _pi_parse_output),
    Harness("claude", "claude", _CLAUDE_EXECUTABLE, _claude_build_cmd, _claude_parse_output),
    Harness("agy", "agy", _AGY_EXECUTABLE, _agy_build_cmd, _agy_parse_output),
    Harness(
        "cursor-agent", "cursor-agent", _CURSOR_AGENT_EXECUTABLE,
        _cursor_agent_build_cmd, _cursor_agent_parse_output,
    ),
]


def get_harness(harness_id: str) -> Optional[Harness]:
    for h in HARNESSES:
        if h.id == harness_id:
            return h
    return None


def discover_harnesses() -> List[dict]:
    return [
        {"id": h.id, "label": h.label, "available": h.available, "path": h.executable}
        for h in HARNESSES
    ]
