from tunebox import engine
from tunebox.eq import LAYOUT


def test_conf_has_fixed_layout_and_target():
    text = engine.conf_text("alsa_output.example")
    assert text.count("type = builtin") == len(LAYOUT) + 1
    assert 'target.object = "alsa_output.example"' in text
    assert f'node.name = "{engine.EQ_SINK}"' in text and "node.dont-fallback = true" in text
    assert 'output = "b10:Out" input = "b11:In"' in text


def test_units_reference_conf():
    assert str(engine.conf_path()) in engine.unit_text("engine")
    assert "-m tunebox daemon" in engine.unit_text("daemon")
