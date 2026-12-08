"""Thin wrappers around the PipeWire / PulseAudio command-line tools (pactl, pw-dump, pw-cli)."""

from __future__ import annotations

import json
import shutil
import subprocess


def run(*cmd: str, input: str | bytes | None = None, timeout: float = 10) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, input=input, timeout=timeout,
                           text=not isinstance(input, bytes))
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    out = p.stdout if isinstance(p.stdout, str) else p.stdout.decode(errors="replace")
    return p.returncode, out.strip()


def have(tool: str) -> bool:
    return shutil.which(tool) is not None


def pactl_list(what: str) -> list[dict]:
    rc, out = run("pactl", "-f", "json", "list", what)
    if rc or not out:
        return []
    try:
        data = json.loads(out)
    except ValueError:
        return []
    return data if isinstance(data, list) else []


def sinks() -> list[dict]:
    return pactl_list("sinks")


def sources() -> list[dict]:
    return pactl_list("sources")


def sink_inputs() -> list[dict]:
    return pactl_list("sink-inputs")


def default_sink() -> str:
    return run("pactl", "get-default-sink")[1]


def set_default_sink(name: str) -> bool:
    return run("pactl", "set-default-sink", name)[0] == 0


def move_input(index: int | str, sink: str) -> bool:
    return run("pactl", "move-sink-input", str(index), sink)[0] == 0


def nodes() -> list[dict]:
    rc, out = run("pw-dump", timeout=15)
    if rc or not out:
        return []
    try:
        return [o for o in json.loads(out) if o.get("type", "").endswith(":Node")]
    except ValueError:
        return []


def node_id(name: str) -> int | None:
    for o in nodes():
        if o.get("info", {}).get("props", {}).get("node.name") == name:
            return int(o["id"])
    return None


def set_props(name: str, params: list[tuple[str, float]]) -> bool:
    """Set filter-chain control values live on the node called ``name``."""
    nid = node_id(name)
    if nid is None:
        return False
    body = " ".join(f'"{k}" {float(v):.6g}' for k, v in params)
    return run("pw-cli", "set-param", str(nid), "Props", f"{{ params = [ {body} ] }}")[0] == 0


def get_props(name: str) -> dict[str, float]:
    for o in nodes():
        info = o.get("info", {})
        if info.get("props", {}).get("node.name") != name:
            continue
        out: dict[str, float] = {}
        for p in info.get("params", {}).get("Props", []):
            v = p.get("params") or []
            out.update({k: x for k, x in zip(v[::2], v[1::2], strict=False) if isinstance(k, str)})
        return out
    return {}


# ---- media players (pause while measuring) -------------------------------------------------
def _players() -> list[str]:
    rc, out = run("gdbus", "call", "--session", "--dest", "org.freedesktop.DBus",
                  "--object-path", "/org/freedesktop/DBus", "--method",
                  "org.freedesktop.DBus.ListNames")
    if rc:
        return []
    return sorted({w.strip("'\" ,()[]") for w in out.split()
                   if "org.mpris.MediaPlayer2." in w})


def _player(name: str, method: str, *args: str) -> str:
    return run("gdbus", "call", "--session", "--dest", name, "--object-path",
               "/org/mpris/MediaPlayer2", "--method", method, *args)[1]


def pause_players() -> list[str]:
    """Pause every MPRIS player that is playing; returns the ones to resume."""
    paused = []
    for name in _players():
        st = _player(name, "org.freedesktop.DBus.Properties.Get",
                     "org.mpris.MediaPlayer2.Player", "PlaybackStatus")
        if "Playing" in st:
            _player(name, "org.mpris.MediaPlayer2.Player.Pause")
            paused.append(name)
    return paused


def resume_players(names: list[str]) -> None:
    for name in names:
        _player(name, "org.mpris.MediaPlayer2.Player.Play")
