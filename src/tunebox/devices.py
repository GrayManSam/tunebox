"""Output devices: what is connected, what kind it is, and friendly names.

Many USB speakers, DACs and dongles only report their chip ("USB Audio & HID", "USB Audio
Device"), so nothing can tell them apart. tunebox names them with a WirePlumber rule keyed on
the node name, which for USB devices contains the unit's serial number.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import pw
from .config import Config, atomic_write

EQ_SINK = "tunebox_eq"
HW_PREFIX = ("alsa_output.", "bluez_output.")
GENERIC = re.compile(
    r"^(usb[ -]?(audio|audio device|audio & hid|audio and hid|pnp sound device|sound device|"
    r"advanced audio device|2\.0 device|audio dac)|generic usb audio|audio adapter|"
    r"usb headset|headset|speaker|usb speaker|hid|unknown|.*\bsoc\b.*)$", re.I)
CHIP_VENDORS = ("actions", "c-media", "cmedia", "generalplus", "jieli", "savitech", "comtrue",
                "realtek semiconductor", "solid state system", "unknown")
WP_CONF = Path.home() / ".config/wireplumber/wireplumber.conf.d/60-tunebox-names.conf"


@dataclass
class Device:
    node: str               # PipeWire node.name (stable id)
    description: str        # what the system shows now
    kind: str               # usb | bluetooth | hdmi | builtin | other
    product: str
    vendor: str
    generic: bool
    index: int = -1
    volume: int | None = None
    muted: bool = False
    state: str = ""

    def label(self, cfg: Config | None = None) -> str:
        if cfg and (n := cfg.devices.get(self.node)) and n.name:
            return n.name
        return self.description


def classify(s: dict) -> Device:
    p = s.get("properties", {}) or {}
    node = s.get("name", "")
    bus = (p.get("device.bus") or p.get("device.api") or "").lower()
    product = p.get("device.product.name") or p.get("api.alsa.card.name") or ""
    vendor = p.get("device.vendor.name") or ""
    desc = s.get("description") or p.get("node.description") or node
    low = node.lower()
    if node.startswith("bluez_output.") or bus in ("bluetooth", "bluez5"):
        kind = "bluetooth"
    elif "hdmi" in low or "displayport" in desc.lower():
        kind = "hdmi"
    elif bus == "usb" or ".usb-" in low:
        kind = "usb"
    elif node.startswith("alsa_output.pci"):
        kind = "builtin"
    else:
        kind = "other"
    base = re.sub(r"\s+(analog|digital) stereo.*$|\s+\(iec958\).*$", "", desc, flags=re.I).strip()
    # judged on the name shown now, so a device that was already renamed is not flagged
    shown_is_chip = base.lower() == product.strip().lower() or not product.strip()
    generic = kind == "usb" and (
        bool(GENERIC.match(base))
        or (shown_is_chip and any(v in vendor.lower() for v in CHIP_VENDORS)
            and "audio" in base.lower()))
    vol = None
    try:
        chans = (s.get("volume") or {}).values()
        vol = round(max(int(str(c.get("value_percent", "0")).rstrip("%")) for c in chans))
    except (ValueError, TypeError, AttributeError):
        pass
    return Device(node, desc, kind, product, vendor, generic, int(s.get("index", -1)), vol,
                  bool(s.get("mute")), str(s.get("state", "")))


def outputs(sinks: list[dict] | None = None) -> list[Device]:
    """Hardware outputs only (no virtual/filter sinks)."""
    sinks = pw.sinks() if sinks is None else sinks
    return [classify(s) for s in sinks if s.get("name", "").startswith(HW_PREFIX)]


def _q(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def names_conf(cfg: Config) -> str:
    """WirePlumber rules giving each renamed device its friendly name."""
    alsa, bluez = [], []
    for node, dc in sorted(cfg.devices.items()):
        if not dc.name:
            continue
        rule = (f"  {{\n    matches = [ {{ node.name = {_q(node)} }} ]\n"
                f"    actions = {{ update-props = {{ node.description = {_q(dc.name)} "
                f"node.nick = {_q(dc.name)} }} }}\n  }}")
        (bluez if node.startswith("bluez_") else alsa).append(rule)
    out = ["# written by tunebox: friendly names for audio outputs (`tunebox rename`)"]
    if alsa:
        out.append("monitor.alsa.rules = [\n" + "\n".join(alsa) + "\n]")
    if bluez:
        out.append("monitor.bluez.rules = [\n" + "\n".join(bluez) + "\n]")
    return "\n".join(out) + "\n"


def write_names(cfg: Config, path: Path = WP_CONF) -> Path:
    atomic_write(path, names_conf(cfg))
    return path


def restart_wireplumber() -> bool:
    return pw.run("systemctl", "--user", "restart", "wireplumber", timeout=20)[0] == 0
