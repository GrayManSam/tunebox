import numpy as np
import pytest

from tunebox.eq import LIMITS, Band, Profile, band_response, slot_params, slots


def at(b, f):
    return float(band_response(b, np.array([f]))[0])


def test_peaking_hits_gain_at_center():
    assert at(Band("peaking", 1000, 1.0, 6.0), 1000) == pytest.approx(6.0, abs=0.01)
    assert at(Band("peaking", 1000, 1.0, 6.0), 50) == pytest.approx(0.0, abs=0.2)


def test_shelves_reach_their_gain():
    assert at(Band("lowshelf", 200, 0.7, 4.0), 20) == pytest.approx(4.0, abs=0.2)
    assert at(Band("lowshelf", 200, 0.7, 4.0), 5000) == pytest.approx(0.0, abs=0.1)
    assert at(Band("highshelf", 5000, 0.7, -3.0), 18000) == pytest.approx(-3.0, abs=0.3)


def test_highpass_cuts_below_corner():
    hp = Band("highpass", 100, 0.71)
    assert at(hp, 100) == pytest.approx(-3.0, abs=0.2)
    assert at(hp, 25) < -20
    assert at(hp, 1000) == pytest.approx(0.0, abs=0.1)


def test_auto_preamp_prevents_boost_above_zero():
    p = Profile(0, [Band("peaking", 3000, 1.0, 5.0)])
    p.auto_preamp()
    f = np.geomspace(20, 20000, 300)
    assert p.response(f).max() <= 0.0


def test_slots_fill_layout_and_reject_overflow():
    p = Profile(-3, [Band("peaking", 100 * (i + 1), 1, -1) for i in range(LIMITS["peaking"])])
    assert len(slots(p)) == 11
    params = dict(slot_params(p))
    assert params["b0:Gain"] == -3
    assert params["b3:Freq"] == 100
    with pytest.raises(ValueError):
        slots(Profile(0, [Band("highpass", 40, 0.7)] * 2))


def test_flat_profile_is_flat():
    f = np.geomspace(20, 20000, 100)
    resp = Profile().response(f)
    assert np.allclose(resp, 0)
    # neutral slots (what an empty profile loads into the engine) are flat above 20 Hz
    total = sum(band_response(b, f) for b in slots(Profile()))
    assert np.abs(total).max() < 0.1


def test_roundtrip_dict():
    p = Profile(-4.5, [Band("peaking", 105, 1.2, -5.5), Band("highshelf", 9000, 0.7, 2)], "x")
    assert Profile.from_dict(p.to_dict()).to_dict() == p.to_dict()


def test_bad_kind():
    with pytest.raises(ValueError):
        Band("notch", 100)
