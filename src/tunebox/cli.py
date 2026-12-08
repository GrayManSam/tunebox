"""tunebox command line. With no command it opens the TUI."""

from __future__ import annotations

import argparse
import os
import selectors
import subprocess
import sys
import time
from datetime import datetime

from . import __version__, engine, pw
from .config import Config, config_dir, slug
from .devices import outputs, restart_wireplumber, write_names
from .router import activate, current, cycle_order, find, next_output, reconcile


def _need_tools() -> None:
    missing = [t for t in ("pactl", "pw-dump", "pw-cli", "pacat", "parec") if not pw.have(t)]
    if missing:
        sys.exit(f"tunebox needs PipeWire with its pulse tools; missing: {', '.join(missing)}")


def cmd_list(cfg: Config, _a) -> int:
    cur = current()
    for d in outputs():
        dc = cfg.devices.get(d.node)
        mark = "▶" if d.node == cur else " "
        prof = (dc.profile if dc and dc.profile else "-")
        flags = (" (generic name)" if d.generic and not (dc and dc.name) else "") + \
                ("" if not dc or dc.cycle else " [not in cycle]")
        print(f"{mark} {d.label(cfg):32} {d.kind:9} profile: {prof:16}{flags}")
        print(f"    {d.node}")
    return 0


def cmd_status(cfg: Config, _a) -> int:
    cur = current()
    print(f"output:  {cur or '?'}")
    print(f"engine:  {'running' if engine.running() else 'stopped'}"
          f"{' -> ' + (engine.output_sink() or '?') if engine.running() else ''}")
    print(f"default: {pw.default_sink()}   bypass: {'on' if cfg.bypass else 'off'}")
    inst = {True: "installed", False: "not installed"}
    print(f"service: engine {inst[engine.unit_installed()]}, "
          f"auto-switch {inst[engine.unit_installed(engine.DAEMON_UNIT)]}")
    print(f"config:  {cfg.path}")
    return 0


def cmd_use(cfg: Config, a) -> int:
    d = find(cfg, a.device)
    if not d:
        print(f"no output matches {a.device!r}; see `tunebox list`", file=sys.stderr)
        return 1
    print(f"🔊 {d.label(cfg)} ({activate(d.node, cfg)})")
    return 0


def cmd_cycle(cfg: Config, _a) -> int:
    d = next_output(cfg, current())
    if not d:
        print("no outputs to cycle through", file=sys.stderr)
        return 1
    print(f"🔊 {d.label(cfg)} ({activate(d.node, cfg)})")
    n = len(cycle_order(cfg))
    if n < 2:
        print("   (only one output is connected)")
    return 0


def cmd_rename(cfg: Config, a) -> int:
    d = find(cfg, a.device)
    if not d:
        print(f"no output matches {a.device!r}", file=sys.stderr)
        return 1
    cfg.device(d.node).name = a.name or None
    cfg.save()
    path = write_names(cfg)
    print(f"saved: {d.node} -> {a.name or '(system name)'}  [{path}]")
    if a.apply:
        restart_wireplumber()
        print("WirePlumber restarted: the new name is live")
    else:
        print("applies at next login, or now with --apply (restarts WirePlumber: audio blips)")
    return 0


def cmd_bypass(cfg: Config, a) -> int:
    cfg.bypass = {"on": True, "off": False}.get(a.state, not cfg.bypass)
    cfg.save()
    cur = current()
    if cur and cur in {d.node for d in outputs()}:
        activate(cur, cfg)
    print(f"EQ bypass {'on' if cfg.bypass else 'off'}")
    return 0


def cmd_measure(cfg: Config, a) -> int:
    from . import autoeq, measure
    d = find(cfg, a.device) if a.device else find(cfg, current() or "")
    if not d:
        print("which output? `tunebox measure <device>`", file=sys.stderr)
        return 1
    mic = a.mic or cfg.mic or _default_mic()
    if not mic:
        print("no microphone found; pass --mic <source> (see `pactl list short sources`)",
              file=sys.stderr)
        return 1
    cal = measure.load_cal(a.cal or cfg.mic_cal) if (a.cal or cfg.mic_cal) else None
    print(f"measuring {d.label(cfg)} with {mic} at {a.level:+.0f} dBFS: two 6-second sweeps")
    paused = pw.pause_players() if not a.no_pause else []
    try:
        res = measure.measure(d.node, mic, a.level, cal=cal)
    finally:
        pw.resume_players(paused)
    print(f"mic peak {res.mic_peak:+.1f} dBFS, noise {res.noise:+.1f} dBFS, "
          f"run-to-run {res.spread:.1f} dB")
    if res.mic_peak > -3:
        print("warning: the mic was close to clipping; use a lower --level")
    if res.mic_peak - res.noise < 25:
        print("warning: the sweep was barely louder than the room; use a higher --level")
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    path = config_dir() / "measurements" / f"{slug(d.label(cfg))}-{stamp}.json"
    measure.save(res, path, {"device": d.node, "label": d.label(cfg), "mic": mic})
    prof, info = autoeq.fit(res.db, bass=cfg.target_bass, tilt=cfg.target_tilt,
                            strength=a.strength if a.strength is not None else cfg.strength)
    print(f"usable range {info['range'][0]}-{info['range'][1]} Hz; "
          f"error {info['rms_before']} -> {info['rms_after']} dB rms")
    print(f"auto-EQ: preamp {prof.preamp:+.1f} dB")
    for b in prof.bands:
        print(f"  {b.kind:9} {b.freq:7.0f} Hz  Q {b.q:4.2f}  {b.gain:+5.1f} dB")
    print(f"saved measurement: {path}")
    if a.apply:
        name = a.profile or slug(d.label(cfg))
        cfg.profiles[name] = prof
        cfg.device(d.node).profile = name
        cfg.save()
        print(f"profile '{name}' saved and assigned; {activate(d.node, cfg)}")
    else:
        print("run again with --apply to save it as this output's profile")
    return 0


def _default_mic() -> str | None:
    rc, out = pw.run("pactl", "get-default-source")
    srcs = [s.get("name", "") for s in pw.sources()]
    hw = [s for s in srcs if s.startswith(("alsa_input.", "bluez_input."))]
    if out in hw:
        return out
    return hw[0] if hw else None


def cmd_daemon(cfg: Config, _a) -> int:
    """Follow output changes: apply each device's profile when it becomes the output."""
    def step() -> None:
        nonlocal cfg
        cfg = Config.load(cfg.path)
        try:
            msg = reconcile(cfg)
            if msg:
                print(msg, flush=True)
        except Exception as e:              # keep running; next event retries
            print(f"error: {e}", file=sys.stderr, flush=True)

    step()
    while True:
        p = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE, bufsize=0)
        assert p.stdout
        sel = selectors.DefaultSelector()
        sel.register(p.stdout, selectors.EVENT_READ)
        dirty = False
        while p.poll() is None:
            if sel.select(timeout=0.4):             # an event: wait for the burst to settle
                chunk = os.read(p.stdout.fileno(), 65536).decode(errors="replace")
                if not chunk:
                    break
                for line in chunk.splitlines():
                    if ("sink" in line or "server" in line or "card" in line) \
                            and "sink-input" not in line:
                        dirty = True
            elif dirty:
                dirty = False
                step()
        time.sleep(2)                               # PipeWire restarted: resubscribe
        step()


def cmd_easyeffects(_cfg: Config, a) -> int:
    from . import compat
    missing = compat.ee_missing()
    if not compat.ee_presets():
        print("EasyEffects presets not found: nothing to do")
        return 0
    if not missing:
        print("all EasyEffects output presets already ignore tunebox")
        return 0
    if not a.fix:
        print(f"{len(missing)} EasyEffects preset(s) would also process tunebox's output "
              "(double EQ):")
        for p in missing:
            print(f"  {p}")
        print("run `tunebox easyeffects --fix` to add tunebox to their blocklists")
        return 1
    for p in compat.ee_fix():
        print(f"fixed {p} (backup .bak-tunebox)")
    print("reload the active preset in EasyEffects (or restart it) to pick it up")
    return 0


def cmd_install(cfg: Config, _a) -> int:
    for path in engine.install_units():
        print(f"installed {path}")
    cfg.save()
    print("engine + auto-switch are running and start at login")
    return 0


def cmd_uninstall(_cfg: Config, _a) -> int:
    engine.uninstall_units()
    print("services removed (config and profiles kept in ~/.config/tunebox)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tunebox", description="Measure, EQ and switch your "
                                 "speakers and headphones on PipeWire.")
    ap.add_argument("--version", action="version", version=f"tunebox {__version__}")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("tui", help="open the setup wizard / tuner (default)")
    sub.add_parser("list", help="list outputs")
    sub.add_parser("status", help="what is playing where")
    p = sub.add_parser("use", help="switch to an output (name, part of it, or kind: usb, hdmi...)")
    p.add_argument("device")
    sub.add_parser("cycle", help="switch to the next output")
    p = sub.add_parser("rename", help="give an output a friendly name")
    p.add_argument("device")
    p.add_argument("name", nargs="?", default="")
    p.add_argument("--apply", action="store_true", help="restart WirePlumber now")
    p = sub.add_parser("bypass", help="turn the EQ off/on (A/B)")
    p.add_argument("state", nargs="?", choices=["on", "off", "toggle"], default="toggle")
    p = sub.add_parser("measure", help="measure an output with a mic and fit an auto-EQ")
    p.add_argument("device", nargs="?")
    p.add_argument("--mic", help="PipeWire source to record with")
    p.add_argument("--cal", help="mic calibration file (freq dB per line)")
    p.add_argument("--level", type=float, default=-18.0, help="sweep level, dBFS (default -18)")
    p.add_argument("--strength", type=float, help="0-1: how much of the error to correct")
    p.add_argument("--profile", help="profile name to save as")
    p.add_argument("--apply", action="store_true", help="save + use the auto-EQ profile")
    p.add_argument("--no-pause", action="store_true", help="don't pause media players")
    p = sub.add_parser("easyeffects", help="check/fix EasyEffects double-processing tunebox")
    p.add_argument("--fix", action="store_true", help="add tunebox to its preset blocklists")
    sub.add_parser("daemon", help="run the auto-switch loop (normally via systemd)")
    sub.add_parser("install", help="install + start the engine and auto-switch services")
    sub.add_parser("uninstall", help="remove the services")
    a = ap.parse_args(argv)
    _need_tools()
    cfg = Config.load()
    if a.cmd in (None, "tui"):
        from .tui import run
        return run(cfg)
    return {"list": cmd_list, "status": cmd_status, "use": cmd_use, "cycle": cmd_cycle,
            "rename": cmd_rename, "bypass": cmd_bypass, "measure": cmd_measure,
            "daemon": cmd_daemon, "install": cmd_install, "easyeffects": cmd_easyeffects,
            "uninstall": cmd_uninstall}[a.cmd](cfg, a)


if __name__ == "__main__":
    raise SystemExit(main())
