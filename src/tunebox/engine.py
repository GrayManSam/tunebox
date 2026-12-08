"""The EQ engine: one PipeWire filter-chain with a fixed band layout.

Apps play into the virtual sink ``tunebox_eq``; its output stream ``tunebox_eq_out`` is linked
to the real device. Switching devices moves that one stream and loads the device's profile
into the running graph as control values, so nothing restarts and the music does not stop.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import pw
from .config import atomic_write, config_dir
from .eq import LAYOUT, NEUTRAL, Profile, slot_params

EQ_SINK = "tunebox_eq"
EQ_OUT = "tunebox_eq_out"
ENGINE_UNIT = "tunebox-eq.service"
DAEMON_UNIT = "tunebox.service"
UNIT_DIR = Path.home() / ".config/systemd/user"


def conf_path() -> Path:
    return config_dir() / "engine.conf"


def conf_text(target: str | None) -> str:
    kinds = ["highshelf"] + LAYOUT
    nodes, links = [], []
    for i, kind in enumerate(kinds):
        b = NEUTRAL[kind] if i else None
        freq, q, gain = (0.0, 1.0, 0.0) if b is None else (b.freq, b.q, b.gain)
        nodes.append(f'{{ type = builtin name = b{i} label = bq_{kind} '
                     f'control = {{ "Freq" = {freq} "Q" = {q} "Gain" = {gain} }} }}')
        if i:
            links.append(f'{{ output = "b{i - 1}:Out" input = "b{i}:In" }}')
    tgt = f' target.object = "{target}"' if target else ""
    nl = "\n                    "
    return f"""# written by tunebox - EQ engine (fixed layout; profiles load live as control values)
context.properties = {{ log.level = 1 }}
context.spa-libs = {{
    audio.convert.* = audioconvert/libspa-audioconvert
    support.*       = support/libspa-support
}}
context.modules = [
    {{ name = libpipewire-module-rt args = {{ nice.level = -11 }} flags = [ ifexists nofail ] }}
    {{ name = libpipewire-module-protocol-native }}
    {{ name = libpipewire-module-client-node }}
    {{ name = libpipewire-module-adapter }}
    {{ name = libpipewire-module-filter-chain
        args = {{
            node.description = "tunebox EQ"
            media.name = "tunebox EQ"
            filter.graph = {{
                nodes = [
                    {nl.join(nodes)}
                ]
                links = [
                    {nl.join(links)}
                ]
            }}
            audio.channels = 2
            audio.position = [ FL FR ]
            capture.props = {{ node.name = "{EQ_SINK}" media.class = "Audio/Sink" }}
            playback.props = {{ node.name = "{EQ_OUT}" node.passive = true
                               node.dont-fallback = true application.name = "tunebox"
                               resample.quality = 12{tgt} }}
        }}
    }}
]
"""


def running() -> bool:
    return any(s.get("name") == EQ_SINK for s in pw.sinks())


def unit_installed(unit: str = ENGINE_UNIT) -> bool:
    return (UNIT_DIR / unit).exists()


def _wait(pred, secs: float = 6.0) -> bool:
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.2)
    return pred()


def start(target: str | None) -> bool:
    atomic_write(conf_path(), conf_text(target))
    if unit_installed():
        pw.run("systemctl", "--user", "restart", ENGINE_UNIT, timeout=20)
    else:
        exe = shutil.which("pipewire") or "pipewire"
        subprocess.Popen([exe, "-c", str(conf_path())], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    return _wait(running) and _wait(lambda: output_sink() is not None, 3) and \
        (target is None or ensure_target(target))


def stop() -> None:
    if unit_installed():
        pw.run("systemctl", "--user", "stop", ENGINE_UNIT, timeout=20)
    pw.run("pkill", "-f", f"pipewire -c {conf_path()}")


def apply(profile: Profile | None) -> bool:
    """Load a profile (None = flat) into the running engine, live."""
    return pw.set_props(EQ_SINK, slot_params(profile))


def _out_input() -> dict | None:
    for si in pw.sink_inputs():
        if (si.get("properties") or {}).get("node.name") == EQ_OUT:
            return si
    return None


def output_sink() -> str | None:
    si = _out_input()
    if not si:
        return None
    idx = si.get("sink")
    return next((s["name"] for s in pw.sinks() if s.get("index") == idx), None)


def retarget(device: str) -> bool:
    si = _out_input()
    return bool(si) and pw.move_input(si["index"], device)


def ensure_target(device: str, tries: int = 4) -> bool:
    """Put the engine output back on ``device`` if something (e.g. EasyEffects) moved it."""
    for _ in range(tries):
        if output_sink() == device:
            time.sleep(0.4)                   # grabs happen right after a stream appears
            if output_sink() == device:
                return True
        retarget(device)
        time.sleep(0.3)
    return output_sink() == device


def unit_text(kind: str) -> str:
    if kind == "engine":
        exe = shutil.which("pipewire") or "/usr/bin/pipewire"
        return f"""[Unit]
Description=tunebox EQ engine (PipeWire filter-chain)
After=pipewire.service
BindsTo=pipewire.service

[Service]
ExecStart={exe} -c {conf_path()}
Restart=on-failure
RestartSec=2

[Install]
WantedBy=pipewire.service
"""
    return f"""[Unit]
Description=tunebox auto-switch (per-device EQ follows the output)
After=pipewire.service wireplumber.service
Wants={ENGINE_UNIT}

[Service]
ExecStart={sys.executable} -m tunebox daemon
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
"""


def install_units() -> list[str]:
    if not conf_path().exists():
        atomic_write(conf_path(), conf_text(None))
    done = []
    for unit, kind in ((ENGINE_UNIT, "engine"), (DAEMON_UNIT, "daemon")):
        atomic_write(UNIT_DIR / unit, unit_text(kind))
        done.append(str(UNIT_DIR / unit))
    pw.run("systemctl", "--user", "daemon-reload")
    pw.run("systemctl", "--user", "enable", "--now", ENGINE_UNIT, DAEMON_UNIT, timeout=30)
    return done


def uninstall_units() -> None:
    pw.run("systemctl", "--user", "disable", "--now", DAEMON_UNIT, ENGINE_UNIT, timeout=30)
    for unit in (DAEMON_UNIT, ENGINE_UNIT):
        (UNIT_DIR / unit).unlink(missing_ok=True)
    pw.run("systemctl", "--user", "daemon-reload")
