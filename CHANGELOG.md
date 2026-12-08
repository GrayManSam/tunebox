# Changelog

## 0.1.0 (unreleased)

First release.

- Wizard (TUI) with Setup, Outputs, Measure and Tune tabs, and a matching CLI.
- Room measurement with an exponential log sweep and any mic, with an optional
  calibration file. Media players pause during the sweep.
- Auto-EQ toward an in-room target, following engineer's rules: cuts preferred,
  broad boosts only, no boosts near the speaker's limits or where it needs a cut,
  preamp set against clipping.
- Live tuning by ear: one fixed-layout PipeWire filter-chain, so profiles and
  band changes load as control values with no gaps.
- A profile per output that turns on by itself when that output is in use
  (`tunebox.service`), with fallback when a device is unplugged.
- Friendly names for generic devices through a WirePlumber rule.
- `tunebox cycle` and `tunebox use` to switch outputs, `tunebox bypass` for A/B.
- EasyEffects check and fix so the two don't EQ the same audio twice.
