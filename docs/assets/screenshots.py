"""Render docs/assets/tui-*.svg from synthetic devices and a synthetic measurement only.

Run from the repository root: python docs/assets/screenshots.py
No real device, config or audio is touched: PipeWire calls are replaced with demo data.
"""

import asyncio
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
tmp = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = f"{tmp}/config"
os.environ["XDG_STATE_HOME"] = f"{tmp}/state"

from tunebox import autoeq, tui  # noqa: E402
from tunebox.config import Config, DeviceCfg  # noqa: E402
from tunebox.devices import Device  # noqa: E402
from tunebox.eq import Band, Profile  # noqa: E402
from tunebox.measure import GRID  # noqa: E402

OUT = Path(__file__).parent
DESK = Device("alsa_output.usb-Demo_USB_Audio_0001-01.analog-stereo", "Desk Speaker", "usb",
              "USB Audio & HID", "Actions", False)
LAPTOP = Device("alsa_output.pci-0000_00_1f.3.analog-stereo", "Built-in Speakers", "builtin",
                "", "", False)
PHONES = Device("bluez_output.00_11_22_33_44_55.1", "Bluetooth Headphones", "bluetooth",
                "", "", False)
DONGLE = Device("alsa_output.usb-Generic_USB_Audio_0002-00.analog-stereo",
                "USB Audio Analog Stereo", "usb", "USB Audio", "C-Media", True)
DEVS = [LAPTOP, DESK, PHONES, DONGLE]

speaker = Profile(0, [Band("highpass", 62, 0.9), Band("peaking", 120, 1.1, 7.5),
                      Band("peaking", 420, 0.9, 2.5), Band("peaking", 3800, 0.7, -6.5),
                      Band("peaking", 1400, 3.0, -2.0), Band("highshelf", 12000, 0.7, -4)])
MEAS = speaker.response(GRID) + 0.8 * np.sin(np.log(GRID) * 7.0) + 60
AUTO, _ = autoeq.fit(MEAS)

tui.outputs = lambda: DEVS
tui.current = lambda: DESK.node
tui.pw.sources = lambda: [{"name": "alsa_input.pci-0000_00_1f.3.analog-stereo",
                           "description": "Built-in Microphone"}]
tui.engine.running = lambda: True
tui.engine.output_sink = lambda: DESK.node
tui.engine.unit_installed = lambda unit="tunebox-eq.service": True
tui.compat.ee_missing = lambda: []
tui.Tunebox._push_live = lambda self, prof: None


def config() -> Config:
    return Config(devices={DESK.node: DeviceCfg(profile="desk-speaker"),
                           PHONES.node: DeviceCfg(profile="headphones"),
                           DONGLE.node: DeviceCfg(cycle=False)},
                  profiles={"desk-speaker": AUTO.copy(),
                            "headphones": Profile(-3, [Band("lowshelf", 105, 0.7, 2),
                                                       Band("peaking", 6000, 2.5, -1.5)])})


async def main() -> None:
    app = tui.Tunebox(config())
    async with app.run_test(size=(118, 36)) as pilot:
        app.meas[DESK.node] = MEAS
        await pilot.pause(0.3)
        app.save_screenshot("tui-setup.svg", str(OUT))
        await pilot.press("2")
        await pilot.pause(0.3)
        app.save_screenshot("tui-outputs.svg", str(OUT))
        await pilot.press("3")
        app.auto = AUTO.copy()
        app.fit()
        await pilot.pause(0.3)
        app.save_screenshot("tui-measure.svg", str(OUT))
        await pilot.press("4")
        await pilot.pause(0.2)
        await pilot.press("down", "down", "down")
        await pilot.pause(0.3)
        app.save_screenshot("tui-tune.svg", str(OUT))
    print("wrote", ", ".join(sorted(p.name for p in OUT.glob("tui-*.svg"))))


asyncio.run(main())
