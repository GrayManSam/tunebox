# tunebox

**Make every speaker and headphone on your Linux machine sound right, and switch between them in one keystroke.**

tunebox is a terminal app (TUI + CLI) for PipeWire that:

- **measures** a speaker in your room with any mic you have (laptop, webcam or headset mic, or a calibrated USB measurement mic),
- **auto-EQs** it toward a natural in-room target,
- lets you **fine-tune by ear, live**: bands move while the music plays, with no gaps or restarts,
- gives **each output its own EQ profile**, applied automatically when it becomes the output, for every app,
- **names generic devices**: no more three outputs all called "USB Audio",
- **cycles outputs** with one command (`tunebox cycle`), ready to bind to a hotkey.

```
 tunebox ─ speaker & headphone EQ for PipeWire
 ┌ 1 Setup ┬ 2 Outputs ┬ 3 Measure ┬ 4 Tune ┐
  Tuning Desk speaker · profile 'desk-speaker' · live
   #   Type       Freq   Q     Gain     +12 ⢀⠤⠤⡀
  pre  preamp                  -5.0      +6 ⠁  ⠈⠢⡀       ⢀⠤⠒⠒⠢⢄
   1   highpass     45   0.71             0 ·····⠑⠤⠤⠤⠤⠒⠉·······⠑⠢⣀···
   2   lowshelf     70   0.70   +2.0     -6         target ⣿ measured ⣿ with EQ ⣿
   3   peaking     105   1.20   -5.5
   4   peaking     300   0.80   -3.0
   5   peaking    3500   0.70   +4.5
   6   highshelf  9000   0.70   +2.0
```

## Why

Small speakers, cheap USB DACs and Bluetooth gear rarely sound balanced out of the box. They boom
around 100 Hz, get muddy at 300 Hz and bury vocals between 2 and 6 kHz. Fixing that properly
takes a measurement, an EQ, and a way to keep the right EQ attached to the right device. Linux
has great building blocks for this (PipeWire filter-chains, WirePlumber rules), and tunebox
puts them together behind a wizard.

## Install

Needs PipeWire with `pipewire-pulse`, which is the default on current Fedora, Ubuntu, Debian,
Arch and openSUSE. The filter-chain module ships with PipeWire.

```sh
pipx install git+https://github.com/GrayManSam/tunebox
tunebox            # opens the setup wizard
```

## The wizard

1. **Setup**: checks PipeWire, installs two small user services (the EQ engine and the
   auto-switcher), and points out what's left to do.
2. **Outputs**: every speaker and headphone. Press `r` to rename a generic one, `enter` to
   switch to it, and `c` to include it in or leave it out of the cycle.
3. **Measure**: pick a mic and press *Run sweep*. tunebox pauses your media players, plays two
   6-second sweeps, and plots the result against the target. *Auto-EQ* fits a correction, and
   *Save & use* makes it that output's profile.
4. **Tune**: adjust by ear while music plays. `←→` gain, `shift+←→` frequency, `- =` Q, `t`
   type, `a` add, `x` delete, `b` A/B (EQ off/on), `s` save.

## CLI

```sh
tunebox list                     # outputs, their profiles, which is active
tunebox use usb                  # switch by name, part of a name, or kind (usb, hdmi, bluetooth)
tunebox cycle                    # next output (bind this to a key)
tunebox rename usb "Desk speaker" --apply
tunebox measure "desk" --apply   # sweep + auto-EQ + save + use
tunebox bypass                   # A/B the EQ
tunebox status
tunebox install | uninstall      # the systemd user services
```

## How it works

- **Engine**: one PipeWire filter-chain (`tunebox_eq`) with a fixed layout of a preamp,
  high-pass, low-shelf, 8 peaking bands and a high-shelf, all RBJ biquads. Since the graph
  never changes shape, switching devices or tweaking a band only sends new control values
  (`pw-cli set-param … Props`). The sound never stops.
- **Routing**: when an output with a profile becomes active, the engine's output is moved to
  it, the profile is loaded, `tunebox_eq` becomes the default sink, and app streams follow.
  Outputs without a profile get audio directly. Streams owned by EasyEffects and other filters
  are left alone.
- **Auto-switch**: `tunebox daemon` watches PipeWire events. Pick an output anywhere (GNOME or
  KDE settings, `pavucontrol`, plugging something in) and its profile follows. If the active
  device is unplugged, it falls back to another one.
- **Measurement**: exponential log sweep with Farina deconvolution, 250 ms window (direct sound
  plus early room), 1/6-octave smoothing. Why not measure with music? A USB speaker runs on
  its own clock, so against the computer's mic the signal drifts by milliseconds over a song.
  That destroys the phase a music-based measurement needs above about 1 kHz. A sweep only
  needs magnitude, so drift doesn't matter.
- **Auto-EQ**: the target is an in-room tilt (-0.8 dB/octave) with +3 dB of bass. The fitter
  finds the range the speaker can actually play and never boosts outside it. Boosts are capped
  at +5 dB and cuts at -9 dB. By default it corrects 75% of the error, because laptop mics
  aren't calibrated. Peaking bands are placed greedily, then refined by pattern search, and
  the preamp is set so nothing clips.
- **Names**: a WirePlumber rule (`~/.config/wireplumber/wireplumber.conf.d/60-tunebox-names.conf`)
  matched on the node name, which for USB devices includes the unit's serial number. Two
  identical speakers can have different names.

## Measuring well

- Put the mic where your head is, not next to the speaker.
- Keep the room quiet. *Check mic* shows the noise floor.
- If the mic records pure silence, look for a hardware privacy switch.
- A laptop mic is fine for fixing the big problems (boom, mud, buried vocals). For more
  accuracy, use a calibrated USB mic and set `"mic_cal": "/path/to/cal.txt"` in
  `~/.config/tunebox/config.json` (a `freq dB` file per line, like the UMIK-1 ones).
- "repeatability" under 1.5 dB means the measurement is trustworthy.

## Files

| what | where |
| --- | --- |
| config, profiles | `~/.config/tunebox/config.json` |
| measurements | `~/.config/tunebox/measurements/` |
| engine graph | `~/.config/tunebox/engine.conf` |
| services | `~/.config/systemd/user/tunebox{,-eq}.service` |
| device names | `~/.config/wireplumber/wireplumber.conf.d/60-tunebox-names.conf` |

## Uninstall

```sh
tunebox uninstall && pipx uninstall tunebox
rm -r ~/.config/tunebox ~/.config/wireplumber/wireplumber.conf.d/60-tunebox-names.conf
```

## Development

```sh
uv venv && uv pip install -e '.[dev]'
.venv/bin/pytest -q && .venv/bin/ruff check src tests
```

The tests run without audio hardware. Measurement is checked against a simulated speaker,
routing against a fake PipeWire, and the TUI headless.

## License

MIT
