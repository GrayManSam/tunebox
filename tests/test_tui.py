import pytest

from tunebox import tui
from tunebox.config import Config, DeviceCfg
from tunebox.devices import Device
from tunebox.eq import Band, Profile

DEV = Device("alsa_output.usb-Example-00.analog-stereo", "USB Audio Analog Stereo", "usb",
             "USB Audio", "Actions", True)


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(tui, "outputs", lambda: [DEV])
    monkeypatch.setattr(tui, "current", lambda: DEV.node)
    monkeypatch.setattr(tui.pw, "sources", lambda: [])
    monkeypatch.setattr(tui.engine, "running", lambda: False)
    cfg = Config(devices={DEV.node: DeviceCfg(profile="desk")},
                 profiles={"desk": Profile(-2, [Band("peaking", 1000, 1, 2)])})
    return tui.Tunebox(cfg)


async def test_tui_tabs_and_tune_keys(app):
    async with app.run_test(size=(140, 45)) as pilot:
        await pilot.press("4")
        assert app.query_one(tui.TabbedContent).active == "tune"
        await pilot.press("down", "right", "right")          # band 1 gain +1 dB
        assert app.edit.bands[0].gain == pytest.approx(3.0)
        await pilot.press("a")
        assert len(app.edit.bands) == 2
        await pilot.press("s")
        assert app.cfg.profiles["desk"].bands[0].gain == pytest.approx(3.0)
        await pilot.press("2")
        assert app.query_one(tui.TabbedContent).active == "outputs"
        await pilot.press("right")                            # tune keys inactive here
        assert app.cfg.profiles["desk"].bands[0].gain == pytest.approx(3.0)
