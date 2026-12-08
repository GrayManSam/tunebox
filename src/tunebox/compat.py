"""Living alongside EasyEffects: keep it from grabbing tunebox's output (double EQ)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

NAMES = ("tunebox",)


def ee_preset_dirs() -> list[Path]:
    home = Path.home()
    dirs = [home / ".config/easyeffects/output", home / ".local/share/easyeffects/output",
            home / ".var/app/com.github.wwmm.easyeffects/config/easyeffects/output",
            home / ".var/app/com.github.wwmm.easyeffects/data/easyeffects/output"]
    return [d for d in dirs if d.is_dir()]


def ee_presets() -> list[Path]:
    return sorted(p for d in ee_preset_dirs() for p in d.glob("*.json"))


def ee_missing() -> list[Path]:
    """EasyEffects output presets that would still process tunebox's stream."""
    out = []
    for p in ee_presets():
        try:
            bl = json.loads(p.read_text()).get("output", {}).get("blocklist", [])
        except (OSError, ValueError, AttributeError):
            continue
        if not all(n in bl for n in NAMES):
            out.append(p)
    return out


def ee_fix() -> list[Path]:
    """Add tunebox to every EasyEffects output preset's blocklist (backup: *.bak-tunebox)."""
    fixed = []
    for p in ee_missing():
        try:
            d = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        bl = d.setdefault("output", {}).setdefault("blocklist", [])
        bl += [n for n in NAMES if n not in bl]
        backup = p.with_name(p.name + ".bak-tunebox")
        if not backup.exists():
            shutil.copy2(p, backup)
        p.write_text(json.dumps(d, indent=4) + "\n")
        fixed.append(p)
    return fixed
