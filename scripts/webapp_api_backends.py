"""Configuration storage and execution for API-based AI backends (Anthropic
native API, or any OpenAI-compatible chat-completions endpoint) as an
alternative to a locally installed CLI harness (scripts/webapp_harnesses.py).
"""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from typing import List, Optional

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
