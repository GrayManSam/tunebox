<p align="center">
  <img src="docs/assets/banner.svg" alt="tunebox: a speaker's boomy, uneven measured response becomes smooth and even with tunebox's EQ, close to the target" width="760">
</p>

# tunebox

**Make every speaker and headphone on your Linux machine sound right, and switch between them in one keystroke.**

tunebox measures a speaker in your room with whatever mic you have, works
out an EQ that fixes it, and lets you fine-tune that EQ by ear while the
music keeps playing. Each speaker and headphone gets its own profile, and
the right one turns on by itself whenever that output is in use, for every
app.

It also gives generic devices a real name, so three outputs called
"USB Audio" become "Desk Speaker", "Headset" and "Kitchen DAC". And
`tunebox cycle` steps through your outputs, ready to bind to a key.

Everything runs on your machine through PipeWire, which current Linux
desktops already use. There's no account, no cloud and no telemetry.

![The Tune tab: the band list on the left, and on the right the measured response, the target, the EQ curve and the result with EQ](docs/assets/tui-tune.svg)

> Early software (`0.1.0`). Tested on Fedora 43 with PipeWire 1.4.11 and
> WirePlumber 1.4 under GNOME. Other distributions with PipeWire should work
> the same way but haven't been tested yet. Commands and file formats can
> change before 1.0.

## Contents

- [Why](#why)
- [Install](#install)
- [Quick start](#quick-start)
- [The wizard](#the-wizard)
- [Switch outputs](#switch-outputs)
- [Measure well](#measure-well)
- [How the auto-EQ decides](#how-the-auto-eq-decides)
- [How it works](#how-it-works)
- [EasyEffects and other EQs](#easyeffects-and-other-eqs)
- [Safety and privacy](#safety-and-privacy)
- [Troubleshooting](#troubleshooting)
- [Command reference](#command-reference)
- [Where things are kept](#where-things-are-kept)
- [Uninstall](#uninstall)
- [Development](#development)

## Why

Small speakers, cheap USB DACs and Bluetooth headphones rarely sound
balanced out of the box. A typical desk speaker booms around 100 Hz, gets
muddy around 300 Hz and buries vocals between 2 and 6 kHz. Your room adds
its own peaks on top.

Fixing that properly takes three things: a measurement, an EQ, and a way to
keep the right EQ attached to the right device as you plug things in and
out. Linux has excellent building blocks for all three (PipeWire
filter-chains and WirePlumber rules), but putting them together by hand
means config files, curve fitting and shell scripts. tunebox does it behind
a wizard.

## Install

You need PipeWire with its PulseAudio tools (`pactl`, `pacat`, `parec`),
which is the default on current Fedora, Ubuntu, Debian, Arch and openSUSE.
The filter-chain module that tunebox uses ships with PipeWire. You also need
Python 3.10 or newer.

```sh
pipx install git+https://github.com/GrayManSam/tunebox
# or with uv
uv tool install git+https://github.com/GrayManSam/tunebox

tunebox
```

`tunebox` with no command opens the wizard. Every step it offers also works
as a plain command (see the [command reference](#command-reference)).

## Quick start

1. Run `tunebox`. The **Setup** tab checks your system and shows what's
   left to do.
2. Press **Install services**. That starts the EQ engine and the
   auto-switcher and makes them start at login.
3. In **Outputs**, give any generic device a name with `r`.
4. In **Measure**, put the mic where your head usually is, then press
   **Run sweep**, **Auto-EQ** and **Save & use**.
5. In **Tune**, play some music you know well and adjust by ear. Press `b`
   to hear the difference, and `s` to save.

## The wizard

The wizard has four tabs. Number keys `1` to `4` switch between them, and
`q` quits.

### 1 Setup

![The Setup tab: a checklist of PipeWire tools, services, outputs, names, mic and profiles](docs/assets/tui-setup.svg)

A checklist of everything tunebox needs: the PipeWire tools, the
filter-chain module, the two services, your outputs, generic names, a mic
and the profiles you have. Each line that still needs work says how to fix
it, and the buttons do the work.

### 2 Outputs

![The Outputs tab: four outputs with their kind, profile and cycle setting; one is flagged as having a generic name](docs/assets/tui-outputs.svg)

Every speaker and headphone that's connected. ▶ marks the one playing now.

| Key | What happens |
| --- | --- |
| Enter | Switch to this output. If it has a profile, the EQ turns on with it |
| `r` | Rename it. Outputs that only report their chip name are flagged |
| `w` | Apply new names now. This restarts WirePlumber, so audio blips for a moment. Otherwise names apply at your next login |
| `c` | Include it in `tunebox cycle` or leave it out |

The output you highlight here is the one the Measure and Tune tabs work on.

### 3 Measure

![The Measure tab: mic, level and strength settings, the auto-EQ result, and a chart of measured response, target and result with auto-EQ](docs/assets/tui-measure.svg)

- **Check mic** records one second of silence and reports the room's noise.
  If the mic records pure silence, it says so (a muted mic or a hardware
  privacy switch).
- **Run sweep** pauses your media players, plays two 6-second sweeps straight
  to the speaker (no EQ), records them, and resumes your music. The chart
  shows the result against the target.
- **Auto-EQ** fits a correction. *Correct* sets how much of the measured
  error it fixes: gentle (50%), normal (75%, the default) or full.
- **Save & use** stores the result as this output's profile and switches to
  it, so you hear it right away.

### 4 Tune

Adjust the profile by ear. Every change plays live on the active output, so
there are no restarts and no gaps.

| Key | What happens |
| --- | --- |
| `↑` `↓` | Pick a band. The first row is the preamp |
| `←` `→` | Gain down or up 0.5 dB |
| `shift+←` `shift+→` or `,` `.` | Frequency down or up a semitone |
| `-` `=` | Narrower or wider (Q) |
| `t` | Change the band's type: peaking, low shelf, high shelf, high pass |
| `a` / `x` | Add a band, delete a band |
| `p` | Set the preamp so nothing can clip |
| `b` | A/B: the EQ off, then on again |
| `s` / `z` | Save, or go back to the saved version |

If the output has a measurement, the chart shows what the speaker measured,
the target and the result with your EQ, as well as the EQ curve itself.

## Switch outputs

```sh
tunebox cycle            # next output
tunebox use desk         # by name, part of a name, or kind: usb, bluetooth, hdmi, builtin
tunebox list             # what's connected and which profile each one has
```

To put `tunebox cycle` on a key in GNOME, go to **Settings → Keyboard →
View and Customize Shortcuts → Custom Shortcuts**, then add the command
`tunebox cycle` (or its full path, `~/.local/bin/tunebox cycle`). In KDE
Plasma, go to **System Settings → Keyboard → Shortcuts → Add New → Command
or Script**.

Picking an output anywhere else works too: the GNOME or KDE sound settings,
`pavucontrol`, or plugging something in. The auto-switcher notices and
applies that output's profile.

## Measure well

- **Mic position matters most.** Put the mic where your head is when you
  listen, not next to the speaker. A laptop on your lap or desk is usually
  close enough.
- **Keep the room quiet** while the sweeps play. *Check mic* shows the noise
  floor.
- **Watch the level.** If tunebox says the mic nearly clipped, pick a lower
  level. If it says the sweep was barely louder than the room, pick a higher
  one.
- **Trust the repeatability.** tunebox plays two sweeps and compares them.
  Under 1.5 dB means the measurement is solid.
- **Laptop mics are fine for the big problems:** boom, mud and buried
  vocals. They aren't calibrated, which is why auto-EQ corrects 75% of the
  error by default and not all of it. With a calibrated USB measurement
  mic, set `"mic_cal"` in the config to its calibration file (one
  `frequency dB` pair per line, like the files that come with a UMIK-1) and
  use the *full* setting.

## How the auto-EQ decides

The target is how a neutral speaker measures in a real room: a gentle
downward tilt of 0.8 dB per octave, with 3 dB of extra bass. Both numbers
are in the config (`target_tilt`, `target_bass`) if you like it brighter or
warmer.

tunebox first finds the range the speaker can really play. Then it places
peaking filters one at a time where the error is largest, refines them all
together, and keeps a filter only if it clearly helps. Along the way it
follows the rules a sound engineer would:

- **Cuts are preferred to boosts.** Boosts are capped at +5 dB and cuts at
  -9 dB.
- **Boosts stay broad** (Q of 1.4 or less). Narrow dips in a room
  measurement are usually reflections that cancel out. Boosting into them
  only works the speaker harder and doesn't fix the dip.
- **No boosts near the speaker's limits.** Nothing within an octave of its
  lowest note, at most +3 dB below 150 Hz (small drivers run out of travel),
  and nothing near the top of its range.
- **No boosts where it needs a cut,** and no stacking a boost and a cut on
  top of each other.
- **The preamp is set so the result can't clip.**

## How it works

- **The engine** is one PipeWire filter-chain, a virtual output called
  `tunebox_eq` with a fixed layout: a preamp, a high-pass, a low shelf, 8
  peaking bands and a high shelf, all standard
  [RBJ biquads](https://www.w3.org/TR/audio-eq-cookbook/). Because the graph
  never changes shape, loading a profile or moving a band only sends new
  control values (`pw-cli set-param … Props`). The sound never stops.
- **Routing.** When an output with a profile becomes active, the engine's
  output is moved to that device, its profile is loaded, `tunebox_eq`
  becomes the default output, and app streams follow. Outputs without a
  profile get audio directly, and the engine idles flat.
- **Auto-switch.** `tunebox daemon` (the `tunebox.service` user service)
  listens for PipeWire events. When the default output changes it applies
  that output's profile. When the active device is unplugged it falls back
  to another one.
- **Measurement** is an exponential log sweep with Farina deconvolution: a
  250 ms window (the direct sound plus early reflections) and 1/6-octave
  smoothing. Why not measure with your music? A USB speaker runs on its own
  clock. Against the computer's mic, the two signals drift apart by
  milliseconds over a song, which destroys the phase information a
  music-based measurement needs above about 1 kHz. A sweep only needs
  magnitude and a few seconds, so drift doesn't matter.
- **Names** come from a WirePlumber rule matched on the device's node name.
  For USB devices that name includes the unit's serial number, so two
  identical speakers can have different names.

## EasyEffects and other EQs

tunebox works alongside EasyEffects, but EasyEffects can grab tunebox's
output and run its own preset on top, giving you two EQs at once. The Setup
tab flags this. **Fix EasyEffects** (or `tunebox easyeffects --fix`) adds
`tunebox` to the ignore list of every EasyEffects output preset and keeps a
`.bak-tunebox` copy of each file it changes. tunebox also checks where its
output went after every switch, and moves it back if something grabbed it.

If another tool already EQs a device (EasyEffects auto-load, a soundbar's
own EQ), don't give that device a tunebox profile as well. An output
without a profile gets audio straight through, untouched.

## Safety and privacy

- **Nothing leaves your machine.** tunebox makes no network connections.
- **Mic audio stays in memory.** Recordings are only used to compute a
  measurement and are never written to disk. Only the resulting frequency
  response is saved.
- **It only changes its own files,** plus two things you ask for: the names
  file in WirePlumber's config folder (when you rename a device) and
  EasyEffects presets (only when you press Fix EasyEffects, with backups).
- **No root.** Everything runs as your user. The services are systemd user
  services.
- **Sweeps are loud enough to hear.** The default level is -18 dBFS, before
  your volume. Turn the volume down before your first sweep, then raise the
  level if tunebox says the room is too noisy.

Report security problems through the [security policy](SECURITY.md).

## Troubleshooting

| Problem | What to do |
| --- | --- |
| The mic records pure silence | Check the mic isn't muted, and look for a hardware privacy switch (many laptops have one for the camera and mic) |
| "repeatability" is high | Something made noise during a sweep, or the mic moved. Run the sweep again |
| I hear the EQ twice | EasyEffects is processing tunebox's output too. Press Fix EasyEffects in Setup |
| A new name doesn't show | Press `w` in Outputs (restarts WirePlumber) or log out and in. Apps that were already open may keep the old name until restarted |
| No sound after switching | Run `tunebox status`. If the engine says it's running but the output is `?`, run `tunebox use <device>` again. `tunebox bypass on` sends audio straight to the device |
| The engine won't start | Check that `pipewire -c filter-chain.conf` works on your system. Some minimal installs leave out PipeWire's filter-chain module |

## Command reference

| Command | What it does |
| --- | --- |
| `tunebox`, `tunebox tui` | Open the wizard |
| `tunebox list` | Outputs, their kind and profile, and which one is playing |
| `tunebox status` | The active output, the engine, the default output and the services |
| `tunebox use DEVICE` | Switch to an output (name, part of one, or `usb`, `bluetooth`, `hdmi`, `builtin`) |
| `tunebox cycle` | Switch to the next output |
| `tunebox rename DEVICE "Name" [--apply]` | Give an output a friendly name. `--apply` restarts WirePlumber now |
| `tunebox measure [DEVICE] [--apply]` | Sweep, fit an auto-EQ and print it. `--apply` saves and uses it. Options: `--mic`, `--cal`, `--level`, `--strength`, `--profile`, `--no-pause` |
| `tunebox bypass [on\|off\|toggle]` | Turn the EQ off and on (A/B) |
| `tunebox easyeffects [--fix]` | Check, or fix, EasyEffects processing tunebox's output |
| `tunebox install`, `tunebox uninstall` | Install and start, or remove, the two user services |
| `tunebox daemon` | The auto-switch loop. The service runs this |

Every command takes `--help`.

## Where things are kept

| What | Where |
| --- | --- |
| Config and profiles | `~/.config/tunebox/config.json` |
| Measurements (frequency response only) | `~/.config/tunebox/measurements/` |
| The engine's graph | `~/.config/tunebox/engine.conf` |
| Which output is selected | `~/.local/state/tunebox/state.json` |
| Services | `~/.config/systemd/user/tunebox.service` and `tunebox-eq.service` |
| Device names | `~/.config/wireplumber/wireplumber.conf.d/60-tunebox-names.conf` |

A profile in `config.json` is plain JSON, so you can share it:

```json
"desk-speaker": {
  "preamp": -5.0,
  "bands": [["highpass", 45, 0.71, 0], ["peaking", 105, 1.2, -5.5],
            ["peaking", 300, 0.8, -3.0], ["peaking", 3500, 0.7, 4.5],
            ["highshelf", 9000, 0.7, 2.0]]
}
```

Each band is `[type, frequency Hz, Q, gain dB]`.

## Uninstall

```sh
tunebox uninstall
pipx uninstall tunebox
rm -r ~/.config/tunebox ~/.local/state/tunebox
rm ~/.config/wireplumber/wireplumber.conf.d/60-tunebox-names.conf
```

If you used Fix EasyEffects, each changed preset has a `.bak-tunebox` copy
next to it.

## Development

```sh
git clone https://github.com/GrayManSam/tunebox && cd tunebox
uv venv && uv pip install -e '.[dev]'
.venv/bin/pytest -q && .venv/bin/ruff check src tests docs
```

The tests need no audio hardware. Measurement is checked against a
simulated speaker, routing against a fake PipeWire, and the wizard runs
headless. CI runs Python 3.10, 3.12 and 3.13 on Ubuntu. Read
[CONTRIBUTING.md](CONTRIBUTING.md) first, and the
[changelog](CHANGELOG.md) shows what changed.

The banner and screenshots are generated from synthetic data:
`python docs/assets/make_banner.py` and `python docs/assets/screenshots.py`.

MIT licensed. tunebox is independent and not affiliated with the PipeWire,
WirePlumber or EasyEffects projects.
