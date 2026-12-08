import numpy as np

from tunebox.eq import Band, Profile
from tunebox.measure import GRID, SR, deconvolve, ir_response, make_sweep, smooth


def apply_biquads(x, prof):
    from tunebox.eq import coeffs
    y = x.copy()
    for b in prof.bands:
        b0, b1, b2, a0, a1, a2 = coeffs(b, SR)
        out = np.zeros_like(y)
        x1 = x2 = y1 = y2 = 0.0
        for i, v in enumerate(y):
            o = (b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2) / a0
            x2, x1, y2, y1 = x1, v, y1, o
            out[i] = o
        y = out
    return y


def test_sweep_recovers_a_known_speaker():
    """A fake 'speaker' (known EQ + delay + noise) is measured back within ~1 dB."""
    speaker = Profile(0, [Band("peaking", 120, 1.0, 7.0), Band("peaking", 3500, 0.8, -6.0),
                          Band("highpass", 60, 0.71)])
    sw = make_sweep(3.0, level_db=-12)
    delay = int(0.055 * SR)
    played = np.concatenate([np.zeros(delay), sw.signal, np.zeros(SR)])
    rec = apply_biquads(played, speaker) + np.random.default_rng(1).normal(0, 1e-4, len(played))
    got = ir_response(deconvolve(rec, sw))
    want = speaker.response(GRID)
    band = (GRID > 80) & (GRID < 15000)
    err = (got - want)[band]
    err -= np.median(err)                     # absolute level is arbitrary
    assert np.percentile(np.abs(err), 90) < 1.0


def test_smooth_flat_stays_flat():
    f = np.linspace(0, 24000, 5000)
    out = smooth(f, np.full_like(f, -10.0), GRID, 1 / 6)
    assert np.allclose(out, -10.0, atol=1e-6)
