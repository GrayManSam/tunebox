"""Choosing the output: per-device EQ, cycling, and keeping it right when things change."""

from __future__ import annotations

import json

from . import engine, pw
from .config import Config, atomic_write, load_state, save_state
from .devices import Device, outputs

SKIP_APPS = ("easyeffects", "tunebox")


def _movable(si: dict) -> bool:
    p = si.get("properties") or {}
    if str(p.get("node.passive", "")).lower() == "true" or p.get("node.name") == engine.EQ_OUT:
        return False
    blob = json.dumps(p).lower()
    return not any(a in blob for a in SKIP_APPS)


def move_streams(to: str, from_sinks: set[str]) -> int:
    names = {s.get("index"): s.get("name") for s in pw.sinks()}
    moved = 0
    for si in pw.sink_inputs():
        if names.get(si.get("sink")) in from_sinks and _movable(si):
            moved += pw.move_input(si["index"], to)
    return moved


def current(st: dict | None = None) -> str | None:
    """The real device sound goes to: the default sink, or the EQ engine's target."""
    d = pw.default_sink()
    if d == engine.EQ_SINK:
        return engine.output_sink() or (st or load_state()).get("selected")
    return d or None


def activate(node: str, cfg: Config, st: dict | None = None) -> str:
    """Make ``node`` the output; through the EQ engine when it has a profile."""
    st = load_state() if st is None else st
    old = {s for s in (st.get("selected"), pw.default_sink()) if s}   # streams follow from here
    prof = None if cfg.bypass else cfg.profile_for(node)
    if prof:
        if not engine.running():
            if not engine.start(node):
                raise RuntimeError("the EQ engine did not start (is PipeWire's filter-chain "
                                   "module installed?)")
        elif engine.output_sink() != node:
            engine.retarget(node)
            engine.ensure_target(node)
        atomic_write(engine.conf_path(), engine.conf_text(node))   # next start links here
        engine.apply(prof)
        pw.set_default_sink(engine.EQ_SINK)
        move_streams(engine.EQ_SINK, (old | {node}) - {engine.EQ_SINK})
        how = f"EQ profile '{cfg.devices[node].profile}'"
    else:
        pw.set_default_sink(node)
        move_streams(node, (old | {engine.EQ_SINK}) - {node})
        if engine.running():
            engine.apply(None)
        how = "bypass" if cfg.bypass and cfg.profile_for(node) else "no EQ profile"
    st["selected"] = node
    save_state(st)
    return how


def cycle_order(cfg: Config, devs: list[Device] | None = None) -> list[Device]:
    devs = outputs() if devs is None else devs
    return [d for d in devs if cfg.devices.get(d.node) is None or cfg.devices[d.node].cycle]


def next_output(cfg: Config, cur: str | None, devs: list[Device] | None = None) -> Device | None:
    order = cycle_order(cfg, devs)
    if not order:
        return None
    nodes = [d.node for d in order]
    i = nodes.index(cur) if cur in nodes else -1
    return order[(i + 1) % len(order)]


def find(cfg: Config, query: str, devs: list[Device] | None = None) -> Device | None:
    devs = outputs() if devs is None else devs
    q = query.lower()
    for d in devs:
        if d.node == query:
            return d
    hits = [d for d in devs if q in d.label(cfg).lower() or q in d.node.lower()
            or q == d.kind]
    return hits[0] if len(hits) >= 1 else None


def reconcile(cfg: Config, st: dict | None = None) -> str | None:
    """One daemon step: make the EQ follow whatever the user (or the system) picked."""
    st = load_state() if st is None else st
    hw = {d.node for d in outputs()}
    d = pw.default_sink()
    sel = st.get("selected")
    if d == engine.EQ_SINK:
        if sel not in hw:                       # selected device unplugged
            fallback = next(iter(sorted(hw)), None)
            return f"{fallback}: {activate(fallback, cfg, st)}" if fallback else None
        if engine.output_sink() not in (sel, None):
            engine.retarget(sel)
        prof = None if cfg.bypass else cfg.profile_for(sel)
        if prof is None:
            return f"{sel}: {activate(sel, cfg, st)}"
        engine.apply(prof)
        return None
    if d in hw and (d != sel or (cfg.profile_for(d) and not cfg.bypass)):
        return f"{d}: {activate(d, cfg, st)}"
    return None
