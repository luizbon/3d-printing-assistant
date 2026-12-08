"""Storage and activation for named printer profiles.

Historically this app assumed exactly one printer, described in a single
hand-edited data/printer-profile.md that cad-operator, print-prep-specialist,
and print-troubleshooter all read fresh. This module adds support for several
named profiles stored in data/printer-profiles.json, with one marked active —
activating a profile rewrites data/printer-profile.md to match it, so every
existing agent instruction keeps working unchanged whether driven through the
web UI or a direct Claude Code slash command.

This is purely additive: if no profile has ever been activated through this
module, data/printer-profile.md is left exactly as the user set it up, and
every agent falls back to reading it directly as before.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PROFILES_FILE = DATA_DIR / "printer-profiles.json"
PROFILE_MD_FILE = DATA_DIR / "printer-profile.md"

FIELDS = ["printer", "build_volume", "nozzle_size", "nozzle_type", "materials", "slicer", "notes"]


def _load_store() -> dict:
    if not PROFILES_FILE.exists():
        return {"active_id": None, "profiles": []}
    try:
        data = json.loads(PROFILES_FILE.read_text())
    except (json.JSONDecodeError, OSError):
        return {"active_id": None, "profiles": []}
    if not isinstance(data, dict):
        return {"active_id": None, "profiles": []}
    profiles = data.get("profiles")
    if not isinstance(profiles, list):
        profiles = []
    profiles = [p for p in profiles if isinstance(p, dict) and p.get("id")]
    active_id = data.get("active_id")
    if not isinstance(active_id, str):
        active_id = None
    return {"active_id": active_id, "profiles": profiles}


def _save_store(profiles: List[dict], active_id: Optional[str]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PROFILES_FILE.write_text(json.dumps({"active_id": active_id, "profiles": profiles}, indent=2))


def load_profiles() -> List[dict]:
    return _load_store()["profiles"]


def get_active_id() -> Optional[str]:
    return _load_store()["active_id"]


def get_profile(profile_id: str) -> Optional[dict]:
    for p in load_profiles():
        if p.get("id") == profile_id:
            return p
    return None


def upsert_profile(profile: dict) -> List[dict]:
    profiles = [p for p in load_profiles() if p.get("id") != profile["id"]]
    profiles.append(profile)
    _save_store(profiles, get_active_id())
    return profiles


def delete_profile(profile_id: str) -> List[dict]:
    profiles = [p for p in load_profiles() if p.get("id") != profile_id]
    active_id = get_active_id()
    if active_id == profile_id:
        active_id = None
    _save_store(profiles, active_id)
    return profiles


def render_markdown(profile: dict) -> str:
    lines = [
        "# Printer Profile",
        "",
        f"- **Printer**: {profile.get('printer', '')}",
        f"- **Build volume**: {profile.get('build_volume', '')}",
        f"- **Nozzle size**: {profile.get('nozzle_size', '')}",
        f"- **Nozzle type**: {profile.get('nozzle_type', '')}",
        f"- **Materials on hand**: {profile.get('materials', '')}",
        f"- **Slicer**: {profile.get('slicer', '')}",
        "",
        f"Notes: {profile.get('notes') or '(none)'}",
    ]
    return "\n".join(lines) + "\n"


def activate_profile(profile_id: str) -> Optional[dict]:
    profile = get_profile(profile_id)
    if profile is None:
        return None
    _save_store(load_profiles(), profile_id)
    PROFILE_MD_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_MD_FILE.write_text(render_markdown(profile))
    return profile
