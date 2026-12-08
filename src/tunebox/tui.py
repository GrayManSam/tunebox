"""The tunebox TUI: setup wizard, outputs, measurement and live tuning."""

from __future__ import annotations

import glob
import json
from datetime import datetime

import numpy as np
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    Select,
    Static,
    TabbedContent,
    TabPane,
)

from . import __version__, autoeq, compat, engine, measure, pw
from .config import Config, config_dir, slug
from .devices import Device, outputs, restart_wireplumber, write_names
from .eq import KINDS, LIMITS, Band, Profile
from .plot import chart
from .router import activate, current

TUNE_KEYS = {"gain_up", "gain_down", "freq_up", "freq_down", "q_up", "q_down", "kind",
             "add_band", "del_band", "preamp", "ab", "save_profile", "revert"}


class RenameScreen(ModalScreen[str | None]):
    DEFAULT_CSS = """
    RenameScreen { align: center middle; }
    #box { width: 64; height: auto; border: round $accent; padding: 1 2; background: $panel; }
    #box Horizontal { height: auto; margin-top: 1; }
    """

    def __init__(self, current_name: str, node: str) -> None:
        super().__init__()
        self.current_name, self.node = current_name, node

    def compose(self) -> ComposeResult:
        with Vertical(id="box"):
            yield Label("Friendly name for this output (empty = system name):")
            yield Label(self.node, classes="dim")
            yield Input(value=self.current_name, id="name")
            with Horizontal():
                yield Button("Save", variant="primary", id="ok")
                yield Button("Cancel", id="cancel")

    @on(Input.Submitted)
    @on(Button.Pressed, "#ok")
    def ok(self) -> None:
        self.dismiss(self.query_one("#name", Input).value.strip())

    @on(Button.Pressed, "#cancel")
    def cancel(self) -> None:
        self.dismiss(None)


class Tunebox(App):
    TITLE = "tunebox"
    SUB_TITLE = f"speaker & headphone EQ for PipeWire · v{__version__}"
    CSS = """
    .help { color: $text-muted; height: auto; margin: 0 1; }
    .row { height: auto; margin: 0 1; }
    .row Label { margin: 1 1 0 0; }
    .row Select { width: 28; }
    .row Button { margin-right: 1; }
    #checklist, #m-log, #t-head { height: auto; margin: 1 1 0 1; }
    #devtable { height: auto; max-height: 14; margin: 1 1; }
    #bands { width: 46; height: auto; max-height: 16; margin: 0 1; }
    #t-plot, #m-plot { margin: 0 1; height: auto; }
    """
    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("1", "tab('setup')", "Setup", show=False),
        Binding("2", "tab('outputs')", "Outputs", show=False),
        Binding("3", "tab('measure')", "Measure", show=False),
        Binding("4", "tab('tune')", "Tune", show=False),
        Binding("right", "gain_up", "gain +", priority=True, show=False),
        Binding("left", "gain_down", "gain -", priority=True, show=False),
        Binding("shift+right,.", "freq_up", "freq +", priority=True, show=False),
        Binding("shift+left,comma", "freq_down", "freq -", priority=True, show=False),
        Binding("equals_sign,plus", "q_up", "Q +", priority=True, show=False),
        Binding("minus", "q_down", "Q -", priority=True, show=False),
        Binding("t", "kind", "type", priority=True, show=False),
        Binding("a", "add_band", "add", priority=True, show=False),
        Binding("x,delete", "del_band", "delete", priority=True, show=False),
        Binding("p", "preamp", "auto preamp", priority=True, show=False),
        Binding("b", "ab", "A/B", priority=True, show=False),
        Binding("s", "save_profile", "save", priority=True, show=False),
        Binding("z", "revert", "revert", priority=True, show=False),
    ]

    def __init__(self, cfg: Config) -> None:
        super().__init__()
        self.cfg = cfg
        self.devs: list[Device] = []
        self.node: str | None = None          # output picked in the Outputs tab
        self.edit: Profile = Profile()        # profile being tuned
        self.ab_off = False                   # A/B: EQ temporarily off
        self.meas: dict[str, np.ndarray] = {}
        self.auto: Profile | None = None

    # ---- layout ---------------------------------------------------------------------------
    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(initial="setup"):
            with TabPane("1 Setup", id="setup"):
                with VerticalScroll():
                    yield Static(id="checklist")
                    with Horizontal(classes="row"):
                        yield Button("Install services", id="install", variant="primary")
                        yield Button("Name & pick outputs →", id="go-outputs")
                        yield Button("Measure →", id="go-measure")
                        yield Button("Fix EasyEffects", id="ee-fix")
                        yield Button("Refresh", id="refresh")
            with TabPane("2 Outputs", id="outputs"):
                yield DataTable(id="devtable", cursor_type="row", zebra_stripes=True)
                yield Static("enter use this output · r rename · c in/out of cycle · "
                             "w apply names now (restarts WirePlumber) · "
                             "then measure (3) or tune (4) the highlighted output",
                             classes="help")
            with TabPane("3 Measure", id="measure"):
                with VerticalScroll():
                    yield Static(id="m-target", classes="help")
                    with Horizontal(classes="row"):
                        yield Label("Mic")
                        yield Select([], id="mic", allow_blank=True, prompt="pick a mic")
                        yield Label("Level")
                        yield Select([(f"{v} dBFS", v) for v in (-30, -24, -18, -12, -8)],
                                     value=-18, id="level", allow_blank=False)
                        yield Label("Correct")
                        yield Select([("gentle 50%", 0.5), ("normal 75%", 0.75),
                                      ("full 100%", 1.0)], value=0.75, id="strength",
                                     allow_blank=False)
                    with Horizontal(classes="row"):
                        yield Button("Check mic", id="check")
                        yield Button("Run sweep", id="sweep", variant="primary")
                        yield Button("Auto-EQ", id="fit")
                        yield Button("Save & use", id="save", variant="success")
                    yield Static(id="m-log")
                    yield Static(id="m-plot")
            with TabPane("4 Tune", id="tune"):
                yield Static(id="t-head")
                with Horizontal():
                    yield DataTable(id="bands", cursor_type="row")
                    yield Static(id="t-plot")
                yield Static("↑↓ band · ←→ gain · shift+←→ or , . frequency · - = Q · t type · "
                             "a add · x delete · p auto preamp · b A/B (EQ off/on) · s save · "
                             "z revert   — changes play live on the active output",
                             classes="help")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#devtable", DataTable).add_columns(" ", "Output", "Kind", "Profile",
                                                            "Cycle", "Note")
        self.query_one("#bands", DataTable).add_columns("#", "Type", "Freq", "Q", "Gain")
        mics = [(s.get("description") or s["name"], s["name"]) for s in pw.sources()
                if s.get("name", "").startswith(("alsa_input.", "bluez_input."))]
        sel = self.query_one("#mic", Select)
        sel.set_options(mics)
        names = [m[1] for m in mics]
        want = self.cfg.mic if self.cfg.mic in names else (names[0] if names else None)
        if want:
            sel.value = want
        self.refresh_all()

    def action_tab(self, tab: str) -> None:
        self.query_one(TabbedContent).active = tab

    def check_action(self, action: str, parameters: tuple) -> bool | None:
        if action in TUNE_KEYS:
            return self.query_one(TabbedContent).active == "tune"
        return True

    # ---- data -----------------------------------------------------------------------------
    def refresh_all(self) -> None:
        self.devs = outputs()
        cur = current()
        if self.node not in {d.node for d in self.devs}:
            self.node = cur if cur in {d.node for d in self.devs} else (
                self.devs[0].node if self.devs else None)
        t = self.query_one("#devtable", DataTable)
        t.clear()
        for d in self.devs:
            dc = self.cfg.devices.get(d.node)
            note = "generic name: press r" if d.generic and not (dc and dc.name) else ""
            t.add_row("▶" if d.node == cur else "", d.label(self.cfg), d.kind,
                      (dc.profile if dc and dc.profile else "-"),
                      "yes" if not dc or dc.cycle else "no", note, key=d.node)
        if self.node:
            t.move_cursor(row=[d.node for d in self.devs].index(self.node))
        self.render_setup()
        self.load_edit()
        self.render_measure_head()

    def dev(self) -> Device | None:
        return next((d for d in self.devs if d.node == self.node), None)

    def render_setup(self) -> None:
        ok = lambda b: "[green]✔[/]" if b else "[yellow]•[/]"  # noqa: E731
        tools = all(pw.have(t) for t in ("pactl", "pw-dump", "pw-cli", "pacat", "parec"))
        fc = bool(glob.glob("/usr/lib*/pipewire-0.3/libpipewire-module-filter-chain.so")
                  + glob.glob("/usr/lib/*/pipewire-0.3/libpipewire-module-filter-chain.so"))
        generic = [d for d in self.devs if d.generic and not
                   (self.cfg.devices.get(d.node) and self.cfg.devices[d.node].name)]
        with_prof = [d for d in self.devs if self.cfg.profile_for(d.node)]
        mic = bool(self.query_one("#mic", Select).value not in (None, Select.BLANK))
        lines = [
            "[b]Welcome to tunebox[/b] — get every speaker and headphone sounding right.\n",
            f"{ok(tools)} PipeWire tools (pactl, pw-cli, pacat, parec)",
            f"{ok(fc)} PipeWire filter-chain module",
            f"{ok(engine.unit_installed())} EQ engine service"
            f"{'' if engine.unit_installed() else '  → Install services'}",
            f"{ok(engine.unit_installed(engine.DAEMON_UNIT))} auto-switch service "
            "(each output gets its own EQ automatically)",
            f"{ok(bool(self.devs))} {len(self.devs)} output(s) connected",
            *([f"{ok(False)} EasyEffects would EQ tunebox's output a second time in "
               f"{len(ee)} preset(s)  → Fix EasyEffects"] if (ee := compat.ee_missing())
              else []),
            f"{ok(not generic)} generic names: "
            + (", ".join(d.description for d in generic) + "  → Outputs, press r"
               if generic else "none"),
            f"{ok(mic)} a microphone for measuring (laptop/webcam/headset mic works)",
            f"{ok(bool(with_prof))} outputs with an EQ profile: "
            + (", ".join(d.label(self.cfg) for d in with_prof) or "none yet  → Measure"),
            "\nSteps: install services → name generic outputs → measure each speaker "
            "→ fine-tune by ear in Tune.",
        ]
        self.query_one("#checklist", Static).update("\n".join(lines))

    def render_measure_head(self) -> None:
        d = self.dev()
        self.query_one("#m-target", Static).update(
            f"Measuring: [b]{d.label(self.cfg)}[/b] ({d.kind}) — pick another in Outputs. "
            "Put the mic where you listen, keep the room quiet; media players pause "
            "automatically." if d else "No output connected.")

    def profile_name(self) -> str:
        d = self.dev()
        dc = self.cfg.devices.get(self.node or "")
        return (dc.profile if dc and dc.profile else slug(d.label(self.cfg) if d else "device"))

    def load_edit(self) -> None:
        p = self.cfg.profile_for(self.node) if self.node else None
        self.edit = p.copy() if p else Profile()
        self.render_tune()

    def latest_meas(self) -> np.ndarray | None:
        if self.node in self.meas:
            return self.meas[self.node]
        files = sorted((config_dir() / "measurements").glob("*.json"), reverse=True)
        for f in files:
            try:
                if json.loads(f.read_text()).get("device") == self.node:
                    self.meas[self.node] = measure.load(f)
                    return self.meas[self.node]
            except (OSError, ValueError, KeyError):
                continue
        return None

    def plot_width(self, reserve: int = 0) -> int:
        return max(40, self.size.width - reserve - 4)

    # ---- outputs tab ----------------------------------------------------------------------
    @on(DataTable.RowHighlighted, "#devtable")
    def picked(self, ev: DataTable.RowHighlighted) -> None:
        if ev.row_key and ev.row_key.value != self.node:
            self.node = ev.row_key.value
            self.load_edit()
            self.render_measure_head()

    @on(DataTable.RowSelected, "#devtable")
    def use(self, ev: DataTable.RowSelected) -> None:
        self.node = ev.row_key.value
        self._activate(self.node)

    @work(thread=True, exclusive=True, group="route")
    def _activate(self, node: str) -> None:
        try:
            how = activate(node, self.cfg)
            self.call_from_thread(self.notify, f"Now playing on {self._label(node)} ({how})")
        except Exception as e:
            self.call_from_thread(self.notify, str(e), severity="error")
        self.call_from_thread(self.refresh_all)

    def _label(self, node: str) -> str:
        d = next((d for d in self.devs if d.node == node), None)
        return d.label(self.cfg) if d else node

    def key_r(self) -> None:
        if self.query_one(TabbedContent).active != "outputs" or not self.node:
            return
        d = self.dev()
        dc = self.cfg.devices.get(self.node)

        def done(name: str | None) -> None:
            if name is None or not self.node:
                return
            self.cfg.device(self.node).name = name or None
            self.cfg.save()
            write_names(self.cfg)
            self.notify("Name saved. Press w to apply now (restarts WirePlumber, audio blips) "
                        "or it applies at next login.")
            self.refresh_all()

        self.push_screen(RenameScreen((dc.name if dc and dc.name else d.description) if d else "",
                                      self.node), done)

    def key_c(self) -> None:
        if self.query_one(TabbedContent).active == "outputs" and self.node:
            dc = self.cfg.device(self.node)
            dc.cycle = not dc.cycle
            self.cfg.save()
            self.refresh_all()

    def key_w(self) -> None:
        if self.query_one(TabbedContent).active == "outputs":
            self._restart_wp()

    @work(thread=True, exclusive=True, group="wp")
    def _restart_wp(self) -> None:
        ok = restart_wireplumber()
        self.call_from_thread(self.notify, "WirePlumber restarted: names are live" if ok
                              else "could not restart WirePlumber", severity="information"
                              if ok else "error")
        self.call_from_thread(self.set_timer, 2.0, self.refresh_all)

    # ---- setup tab ------------------------------------------------------------------------
    @on(Button.Pressed, "#install")
    def install(self) -> None:
        self._install()

    @work(thread=True, exclusive=True, group="install")
    def _install(self) -> None:
        try:
            engine.install_units()
            self.cfg.save()
            msg = "Services installed and running; they start at login."
            self.call_from_thread(self.notify, msg)
        except Exception as e:
            self.call_from_thread(self.notify, f"install failed: {e}", severity="error")
        self.call_from_thread(self.refresh_all)

    @on(Button.Pressed, "#ee-fix")
    def ee_fix(self) -> None:
        fixed = compat.ee_fix()
        self.notify(f"Added tunebox to {len(fixed)} EasyEffects preset blocklist(s); reload "
                    "the active preset in EasyEffects." if fixed else "Nothing to fix.")
        self.render_setup()

    @on(Button.Pressed, "#go-outputs")
    def go_outputs(self) -> None:
        self.action_tab("outputs")

    @on(Button.Pressed, "#go-measure")
    def go_measure(self) -> None:
        self.action_tab("measure")

    @on(Button.Pressed, "#refresh")
    def do_refresh(self) -> None:
        self.refresh_all()

    # ---- measure tab ----------------------------------------------------------------------
    def _mic(self) -> str | None:
        v = self.query_one("#mic", Select).value
        return None if v in (None, Select.BLANK) else str(v)

    def mlog(self, text: str) -> None:
        self.query_one("#m-log", Static).update(text)

    @on(Button.Pressed, "#check")
    def check(self) -> None:
        if self._mic():
            self._check(self._mic())

    @work(thread=True, exclusive=True, group="measure")
    def _check(self, mic: str) -> None:
        rms, peak = measure.mic_level(mic, 1.0)
        if peak <= -199:
            msg = ("[red]The mic records pure silence.[/] It is muted, or a hardware privacy "
                   "switch is off.")
        else:
            msg = (f"Room noise: {rms:+.0f} dBFS rms, peak {peak:+.0f}. "
                   + ("Quiet enough." if rms < -45 else "[yellow]Noisy room: use a higher "
                      "level or wait for quiet.[/]"))
        self.call_from_thread(self.mlog, msg)

    @on(Button.Pressed, "#sweep")
    def sweep(self) -> None:
        mic, d = self._mic(), self.dev()
        if not mic or not d:
            self.notify("pick a mic and an output first", severity="warning")
            return
        self.cfg.mic = mic
        self.cfg.save()
        self.mlog("Playing two 6-second sweeps… keep quiet.")
        self._sweep(d.node, d.label(self.cfg), mic, float(self.query_one("#level", Select).value))

    @work(thread=True, exclusive=True, group="measure")
    def _sweep(self, node: str, label: str, mic: str, level: float) -> None:
        cal = None
        try:
            if self.cfg.mic_cal:
                cal = measure.load_cal(self.cfg.mic_cal)
        except (OSError, ValueError) as e:
            self.call_from_thread(self.notify, f"mic calibration ignored: {e}",
                                  severity="warning")
        paused = pw.pause_players()
        try:
            res = measure.measure(node, mic, level, cal=cal)
        except Exception as e:
            self.call_from_thread(self.mlog, f"[red]Measurement failed:[/] {e}")
            return
        finally:
            pw.resume_players(paused)
        path = config_dir() / "measurements" / f"{slug(label)}-{datetime.now():%Y%m%d-%H%M%S}.json"
        measure.save(res, path, {"device": node, "label": label, "mic": mic})
        self.meas[node] = res.db
        notes = []
        if res.mic_peak > -3:
            notes.append("[yellow]mic nearly clipped: pick a lower level[/]")
        if res.mic_peak - res.noise < 25:
            notes.append("[yellow]sweep barely above room noise: pick a higher level[/]")
        trust = "good" if res.spread < 1.5 else "shaky (noise or movement?)"
        self.call_from_thread(
            self.mlog, f"Done. Mic peak {res.mic_peak:+.0f} dBFS, room {res.noise:+.0f}, "
            f"repeatability {res.spread:.1f} dB ({trust}). " + " ".join(notes)
            + "\nNext: Auto-EQ.")
        self.call_from_thread(self.render_measure_plot)

    @on(Button.Pressed, "#fit")
    def fit(self) -> None:
        m = self.latest_meas()
        if m is None:
            self.notify("run a sweep first", severity="warning")
            return
        st = float(self.query_one("#strength", Select).value)
        self.auto, info = autoeq.fit(m, bass=self.cfg.target_bass, tilt=self.cfg.target_tilt,
                                     strength=st)
        rows = "  ".join(f"{b.kind[:4]} {b.freq:.0f}Hz {b.gain:+.1f}" for b in self.auto.bands)
        self.mlog(f"Auto-EQ: plays {info['range'][0]}–{info['range'][1]} Hz; error "
                  f"{info['rms_before']} → {info['rms_after']} dB.  preamp "
                  f"{self.auto.preamp:+.1f}  {rows}\n"
                  "Save & use to hear it, then fine-tune in Tune.")
        self.render_measure_plot()

    @on(Button.Pressed, "#save")
    def save_auto(self) -> None:
        if not self.auto or not self.node:
            self.notify("run Auto-EQ first", severity="warning")
            return
        name = self.profile_name()
        self.cfg.profiles[name] = self.auto.copy()
        self.cfg.device(self.node).profile = name
        self.cfg.save()
        self.load_edit()
        self._activate(self.node)

    def render_measure_plot(self) -> None:
        m = self.latest_meas()
        if m is None:
            self.query_one("#m-plot", Static).update("")
            return
        target = autoeq.target_curve(measure.GRID, self.cfg.target_bass, self.cfg.target_tilt)
        norm = autoeq.normalize(m, target)
        series = [(measure.GRID, target, "grey50", "target"),
                  (measure.GRID, norm, "yellow", "measured")]
        if self.auto:
            series.append((measure.GRID, norm + self.auto.response(measure.GRID, preamp=False),
                           "green", "with auto-EQ"))
        self.query_one("#m-plot", Static).update(
            chart(series, self.plot_width(), 16, (-18, 12)))

    # ---- tune tab -------------------------------------------------------------------------
    @on(TabbedContent.TabActivated)
    def tab_changed(self, ev: TabbedContent.TabActivated) -> None:
        if ev.pane.id == "tune":
            self.render_tune()
            self.query_one("#bands", DataTable).focus()
        elif ev.pane.id == "measure":
            self.render_measure_plot()

    def render_tune(self) -> None:
        t = self.query_one("#bands", DataTable)
        row = t.cursor_row
        t.clear()
        t.add_row("pre", "preamp", "", "", f"{self.edit.preamp:+.1f}", key="pre")
        for i, b in enumerate(self.edit.bands):
            t.add_row(str(i + 1), b.kind, f"{b.freq:.0f}", f"{b.q:.2f}",
                      f"{b.gain:+.1f}" if b.kind != "highpass" else "", key=str(i))
        if t.row_count:
            t.move_cursor(row=min(max(row, 0), t.row_count - 1))
        d = self.dev()
        live = engine.running() and engine.output_sink() == self.node
        self.query_one("#t-head", Static).update(
            f"[b]{d.label(self.cfg) if d else '-'}[/b] · profile {self.profile_name()}"
            " · " + ("[green]live[/]" if live
                     else "[yellow]not live (enter on it in Outputs)[/]") +
            (" · [red]A/B: EQ OFF[/]" if self.ab_off else ""))
        f = measure.GRID
        series = []
        m = self.latest_meas()
        if m is not None:
            target = autoeq.target_curve(f, self.cfg.target_bass, self.cfg.target_tilt)
            norm = autoeq.normalize(m, target)
            series += [(f, target, "grey50", "target"), (f, norm, "yellow", "measured"),
                       (f, norm + self.edit.response(f, preamp=False), "green", "with EQ")]
        series.append((f, self.edit.response(f, preamp=False), "cyan", "EQ curve"))
        self.query_one("#t-plot", Static).update(chart(series, self.plot_width(52), 18, (-15, 12)))

    def _band(self) -> Band | None:
        r = self.query_one("#bands", DataTable).cursor_row - 1
        return self.edit.bands[r] if 0 <= r < len(self.edit.bands) else None

    def _changed(self) -> None:
        self.render_tune()
        self._push_live(None if self.ab_off else self.edit.copy())

    @work(thread=True, exclusive=True, group="live")
    def _push_live(self, prof: Profile | None) -> None:
        if engine.running() and engine.output_sink() == self.node:
            try:
                engine.apply(prof)
            except ValueError as e:
                self.call_from_thread(self.notify, str(e), severity="error")

    def _adj(self, attr: str, fn) -> None:
        r = self.query_one("#bands", DataTable).cursor_row
        if r == 0 and attr == "gain":
            self.edit.preamp = round(max(min(fn(self.edit.preamp), 6), -24), 1)
        elif (b := self._band()) is not None:
            if attr == "gain" and b.kind == "highpass":
                return
            setattr(b, attr, fn(getattr(b, attr)))
            b.__post_init__()
        self._changed()

    def action_gain_up(self) -> None:
        self._adj("gain", lambda v: round(v + 0.5, 1))

    def action_gain_down(self) -> None:
        self._adj("gain", lambda v: round(v - 0.5, 1))

    def action_freq_up(self) -> None:
        self._adj("freq", lambda v: round(v * 2 ** (1 / 12), 1))

    def action_freq_down(self) -> None:
        self._adj("freq", lambda v: round(v / 2 ** (1 / 12), 1))

    def action_q_up(self) -> None:
        self._adj("q", lambda v: round(v * 1.12, 2))

    def action_q_down(self) -> None:
        self._adj("q", lambda v: round(v / 1.12, 2))

    def action_kind(self) -> None:
        b = self._band()
        if not b:
            return
        order = [k for k in KINDS if k == b.kind or
                 sum(x.kind == k for x in self.edit.bands) < LIMITS[k]]
        b.kind = order[(order.index(b.kind) + 1) % len(order)]
        self._changed()

    def action_add_band(self) -> None:
        if sum(b.kind == "peaking" for b in self.edit.bands) >= LIMITS["peaking"]:
            self.notify("all 8 peaking bands are in use", severity="warning")
            return
        self.edit.bands.append(Band("peaking", 1000.0, 1.0, 0.0))
        self._changed()
        t = self.query_one("#bands", DataTable)
        t.move_cursor(row=t.row_count - 1)

    def action_del_band(self) -> None:
        r = self.query_one("#bands", DataTable).cursor_row - 1
        if 0 <= r < len(self.edit.bands):
            del self.edit.bands[r]
            self._changed()

    def action_preamp(self) -> None:
        self.edit.auto_preamp()
        self._changed()

    def action_ab(self) -> None:
        self.ab_off = not self.ab_off
        self._changed()

    def action_save_profile(self) -> None:
        if not self.node:
            return
        name = self.profile_name()
        self.cfg.profiles[name] = self.edit.copy()
        self.cfg.device(self.node).profile = name
        self.cfg.save()
        self.notify(f"Saved profile '{name}' for {self._label(self.node)}")
        self.refresh_all()

    def action_revert(self) -> None:
        self.ab_off = False
        self.load_edit()
        self._changed()


def run(cfg: Config) -> int:
    Tunebox(cfg).run()
    return 0
