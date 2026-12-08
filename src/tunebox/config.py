"""Config (devices, profiles, settings) and runtime state, stored as JSON under XDG dirs."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .eq import Profile


def config_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "tunebox"


def state_dir() -> Path:
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "tunebox"


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    os.replace(tmp, path)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "device"


@dataclass
class DeviceCfg:
    name: str | None = None        # friendly name (None = keep what the system reports)
    profile: str | None = None     # profile used when this device is the output
    cycle: bool = True             # part of `tunebox cycle`

    def to_dict(self) -> dict:
        return {"name": self.name, "profile": self.profile, "cycle": self.cycle}


@dataclass
class Config:
    devices: dict[str, DeviceCfg] = field(default_factory=dict)
    profiles: dict[str, Profile] = field(default_factory=dict)
    bypass: bool = False
    target_bass: float = 3.0       # auto-EQ target: bass lift below ~150 Hz (dB)
    target_tilt: float = -0.8      # auto-EQ target: slope in dB per octave (in-room tilt)
    strength: float = 0.75         # how much of the measured error auto-EQ corrects
    mic: str | None = None         # preferred measurement source
    mic_cal: str | None = None     # optional mic calibration file (freq dB per line)
    path: Path | None = None

    @classmethod
    def load(cls, path: Path | None = None) -> Config:
        path = path or config_dir() / "config.json"
        try:
            d = json.loads(path.read_text())
        except (OSError, ValueError):
            d = {}
        return cls(
            devices={k: DeviceCfg(v.get("name"), v.get("profile"), v.get("cycle", True))
                     for k, v in d.get("devices", {}).items()},
            profiles={k: Profile.from_dict(v) for k, v in d.get("profiles", {}).items()},
            bypass=bool(d.get("bypass", False)),
            target_bass=float(d.get("target_bass", 3.0)),
            target_tilt=float(d.get("target_tilt", -0.8)),
            strength=float(d.get("strength", 0.75)),
            mic=d.get("mic"), mic_cal=d.get("mic_cal"), path=path)

    def save(self) -> None:
        d = {"devices": {k: v.to_dict() for k, v in sorted(self.devices.items())},
             "profiles": {k: v.to_dict() for k, v in sorted(self.profiles.items())},
             "bypass": self.bypass, "target_bass": self.target_bass,
             "target_tilt": self.target_tilt, "strength": self.strength,
             "mic": self.mic, "mic_cal": self.mic_cal}
        atomic_write(self.path or config_dir() / "config.json", json.dumps(d, indent=2) + "\n")

    def device(self, node: str) -> DeviceCfg:
        return self.devices.setdefault(node, DeviceCfg())

    def profile_for(self, node: str) -> Profile | None:
        dc = self.devices.get(node)
        return self.profiles.get(dc.profile) if dc and dc.profile else None


def load_state() -> dict:
    try:
        return json.loads((state_dir() / "state.json").read_text())
    except (OSError, ValueError):
        return {}


def save_state(st: dict) -> None:
    atomic_write(state_dir() / "state.json", json.dumps(st, indent=2) + "\n")
