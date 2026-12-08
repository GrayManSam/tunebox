import numpy as np

from tunebox.autoeq import fit, normalize, target_curve
from tunebox.eq import Band, Profile
from tunebox.measure import GRID


def speaker_like_supernova():
    """Small desktop speaker: rolls off under 60 Hz, boomy 100-160, recessed presence."""
    p = Profile(0, [Band("highpass", 60, 0.9), Band("peaking", 125, 1.0, 7.0),
                    Band("peaking", 400, 0.8, 3.0), Band("peaking", 4000, 0.7, -6.0)])
    return p.response(GRID)


def test_fit_reduces_error_and_respects_limits():
    meas = speaker_like_supernova() + 70          # arbitrary absolute level
    prof, info = fit(meas, strength=1.0)
    # not all of it: the bass the speaker can't safely play is left alone on purpose
    assert info["rms_after"] < info["rms_before"] * 0.6
    assert prof.fits_layout()
    for b in prof.bands:
        if b.kind == "peaking":
            assert -9 <= b.gain <= 5
    # it cuts the boom and lifts the presence
    eqr = prof.response(GRID, preamp=False)
    assert eqr[np.argmin(abs(GRID - 125))] < -2
    assert eqr[np.argmin(abs(GRID - 4000))] > 2
    # never boosts the deep bass the speaker cannot play
    assert eqr[np.argmin(abs(GRID - 35))] <= 0.5
    # preamp keeps it from clipping
    assert prof.response(GRID).max() <= 0.01


def test_flat_speaker_needs_little():
    target = target_curve(GRID)
    prof, info = fit(target + 50)
    assert all(abs(b.gain) < 1.5 for b in prof.bands if b.kind != "highpass")


def test_normalize_aligns_midrange():
    t = target_curve(GRID)
    n = normalize(t + 33, t)
    assert np.allclose(n, t)


def test_boosts_are_broad_and_away_from_the_edges():
    """Real in-room data from a small USB speaker (1/3-octave, laptop mic)."""
    c = [40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600,
         2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000]
    d = [-24.3, -14.2, -4.6, 1.0, 7.3, 7.2, 6.5, 3.7, 4.3, 3.6, 4.4, 4.8, 3.0, 2.7, -2.3, -2.5,
         -1.3, -4.3, -5.4, -7.0, -6.9, -6.4, -6.2, -5.8, -4.5, -9.3, -14.2]
    meas = np.interp(np.log(GRID), np.log(c), d)
    prof, info = fit(meas)
    lo, hi = info["range"]
    for b in prof.bands:
        if b.kind == "peaking" and b.gain > 0:
            assert b.q <= 1.4 and lo * 2 <= b.freq <= hi / 1.3
            assert b.freq >= 150 or b.gain <= 3
    eqr = prof.response(GRID, preamp=False)
    assert eqr[np.argmin(abs(GRID - 120))] < -1      # trims the boom (target keeps +3 dB bass)
    assert eqr[np.argmin(abs(GRID - 3500))] > 2.5    # brings the presence back
