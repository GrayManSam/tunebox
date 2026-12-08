import pytest

from tunebox import engine, pw, router
from tunebox.config import Config, DeviceCfg, load_state
from tunebox.eq import Band, Profile

SPK = "alsa_output.pci-0000_00_1f.3.analog-stereo"
USB = "alsa_output.usb-Example_Speaker_0001-00.analog-stereo"
BT = "bluez_output.00_11_22_33_44_55.1"


class FakePW:
    def __init__(self):
        self.default = SPK
        self.engine = False
        self.eq_target = None
        self.applied = "unset"
        self.hw = [SPK, USB, BT]
        self.inputs = [{"index": 7, "sink": 0, "properties": {"application.name": "Music"}},
                       {"index": 8, "sink": 0, "properties": {"application.name": "EasyEffects"}}]

    def sinks(self):
        names = self.hw + ([engine.EQ_SINK] if self.engine else [])
        return [{"index": i, "name": n, "description": n, "properties": {}}
                for i, n in enumerate(names)]

    def move(self, idx, sink):
        names = [s["name"] for s in self.sinks()]
        for si in self.inputs:
            if si["index"] == idx:
                si["sink"] = names.index(sink)
        return True


@pytest.fixture
def fake(monkeypatch):
    f = FakePW()
    monkeypatch.setattr(pw, "sinks", f.sinks)
    monkeypatch.setattr(pw, "sink_inputs", lambda: f.inputs)
    monkeypatch.setattr(pw, "default_sink", lambda: f.default)
    monkeypatch.setattr(pw, "set_default_sink", lambda n: setattr(f, "default", n) or True)
    monkeypatch.setattr(pw, "move_input", f.move)
    monkeypatch.setattr(engine, "running", lambda: f.engine)

    def start(target):
        f.engine, f.eq_target = True, target
        return True
    monkeypatch.setattr(engine, "start", start)
    monkeypatch.setattr(engine, "retarget", lambda d: setattr(f, "eq_target", d) or True)
    monkeypatch.setattr(engine, "ensure_target", lambda d: True)
    monkeypatch.setattr(engine, "output_sink", lambda: f.eq_target if f.engine else None)
    monkeypatch.setattr(engine, "apply", lambda p: setattr(f, "applied", p) or True)
    return f


def cfg_with_profile():
    return Config(devices={USB: DeviceCfg(name="Desk speaker", profile="desk")},
                  profiles={"desk": Profile(-3, [Band("peaking", 120, 1, -5)])})


def test_device_with_profile_goes_through_engine(fake):
    cfg = cfg_with_profile()
    how = router.activate(USB, cfg)
    assert "desk" in how
    assert fake.default == engine.EQ_SINK and fake.eq_target == USB
    assert fake.applied is cfg.profiles["desk"]
    names = [s["name"] for s in fake.sinks()]
    assert names[fake.inputs[0]["sink"]] == engine.EQ_SINK      # app stream followed
    assert names[fake.inputs[1]["sink"]] == SPK                 # EasyEffects left alone
    assert load_state()["selected"] == USB


def test_device_without_profile_is_direct_and_engine_flat(fake):
    cfg = cfg_with_profile()
    router.activate(USB, cfg)
    router.activate(BT, cfg)
    assert fake.default == BT and fake.applied is None
    names = [s["name"] for s in fake.sinks()]
    assert names[fake.inputs[0]["sink"]] == BT


def test_bypass_skips_eq(fake):
    cfg = cfg_with_profile()
    cfg.bypass = True
    assert router.activate(USB, cfg) == "bypass"
    assert fake.default == USB


def test_cycle_order_and_skip(fake):
    cfg = cfg_with_profile()
    cfg.device(BT).cycle = False
    devs = router.outputs(fake.sinks())
    assert router.next_output(cfg, SPK, devs).node == USB
    assert router.next_output(cfg, USB, devs).node == SPK        # BT skipped
    assert router.next_output(cfg, None, devs).node == SPK


def test_reconcile_follows_user_choice_and_unplug(fake):
    cfg = cfg_with_profile()
    fake.default = USB                       # user picked the speaker in system settings
    assert router.reconcile(cfg) is not None
    assert fake.default == engine.EQ_SINK
    assert router.reconcile(cfg) is None     # settled: nothing to do
    fake.hw.remove(USB)                      # unplugged
    router.reconcile(cfg)
    assert fake.default in (SPK, BT)


def test_find(fake):
    cfg = cfg_with_profile()
    devs = router.outputs(fake.sinks())
    assert router.find(cfg, "desk", devs).node == USB
    assert router.find(cfg, "bluetooth", devs).node == BT
    assert router.find(cfg, "nothing-like-this", devs) is None
