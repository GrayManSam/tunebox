from tunebox.config import Config, DeviceCfg
from tunebox.devices import classify, names_conf, outputs


def sink(name, desc, **props):
    return {"index": 1, "name": name, "description": desc, "state": "IDLE", "mute": False,
            "volume": {"front-left": {"value_percent": "60%"}}, "properties": props}


USB = sink("alsa_output.usb-Actions_USB_Audio___HID_0000TEST-01.analog-stereo",
           "USB Audio & HID Analog Stereo", **{"device.bus": "usb",
           "device.product.name": "USB Audio & HID",
           "device.vendor.name": "Actions Semiconductor Co., Ltd"})
DAC = sink("alsa_output.usb-FiiO_K3-00.analog-stereo", "FiiO K3 Analog Stereo",
           **{"device.bus": "usb", "device.product.name": "FiiO K3", "device.vendor.name": "FiiO"})
BT = sink("bluez_output.00_11_22_33_44_55.1", "Example Buds", **{"device.api": "bluez5"})
LAPTOP = sink("alsa_output.pci-0000_00_1f.3.analog-stereo", "Built-in Audio Analog Stereo")
HDMI = sink("alsa_output.pci-0000_01_00.1.hdmi-stereo", "HDMI / DisplayPort")
VIRT = sink("easyeffects_sink", "Easy Effects Sink")


def test_classify_kinds_and_generic():
    assert classify(USB).kind == "usb" and classify(USB).generic
    assert classify(DAC).kind == "usb" and not classify(DAC).generic
    assert classify(BT).kind == "bluetooth"
    assert classify(LAPTOP).kind == "builtin"
    assert classify(HDMI).kind == "hdmi"
    assert classify(USB).volume == 60


def test_renamed_generic_device_is_not_flagged():
    renamed = dict(USB, description="Desk Speaker")
    assert not classify(renamed).generic


def test_outputs_skip_virtual_sinks():
    assert [d.node for d in outputs([USB, VIRT, BT])] == [USB["name"], BT["name"]]


def test_names_conf_rules_and_escaping():
    cfg = Config(devices={USB["name"]: DeviceCfg(name='Desk "Nova"'),
                          BT["name"]: DeviceCfg(name="Buds"), DAC["name"]: DeviceCfg()})
    text = names_conf(cfg)
    assert "monitor.alsa.rules" in text and "monitor.bluez.rules" in text
    assert 'node.description = "Desk \\"Nova\\""' in text
    assert DAC["name"] not in text
