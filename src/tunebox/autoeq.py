"""Fit a correction profile to an in-room measurement.

Target: a gentle in-room tilt (what a neutral speaker measures like in a real room) with a
little bass lift. The fitter never boosts outside the range the speaker can actually play,
limits boosts more than cuts, and by default corrects only part of the error, because
laptop and phone mics are not calibrated.

Boost rules (what a sound engineer would do): boosts stay broad (Q <= 1.4), because narrow
dips in a room measurement are usually reflections cancelling out, and boosting into them only
drives the speaker harder. No boosts within an octave of the bass limit, at most +3 dB below
150 Hz (driver excursion), and none near the top of the range.
Narrow filters are only allowed as cuts.
"""

from __future__ import annotations

import numpy as np

from .eq import Band, Profile
from .measure import GRID


def target_curve(f: np.ndarray = GRID, bass: float = 3.0, tilt: float = -0.8,
                 corner: float = 150.0) -> np.ndarray:
    """Target in dB relative to 1 kHz."""
    return tilt * np.log2(f / 1000.0) + bass / (1 + (f / corner) ** 2)


def normalize(meas: np.ndarray, target: np.ndarray, f: np.ndarray = GRID) -> np.ndarray:
    m = (f >= 300) & (f <= 3000)
    return meas - float(np.mean(meas[m] - target[m]))


def usable_range(meas: np.ndarray, target: np.ndarray, f: np.ndarray = GRID) -> tuple[float, float]:
    """Lowest/highest frequency the speaker really plays (relative to the target)."""
    d = meas - target
    lo = 20.0
    for i in np.where(f <= 200)[0][::-1]:
        if d[i] < -8:
            lo = float(f[i])
            break
    hi = 20000.0
    for i in np.where(f >= 4000)[0]:
        if d[i] < -12:
            hi = float(f[i])
            break
    return lo, min(hi, 14000.0)


def _width_q(r: np.ndarray, i: int, f: np.ndarray) -> float:
    half = abs(r[i]) / 2
    sign = np.sign(r[i])
    lo = hi = i
    while lo > 0 and np.sign(r[lo - 1]) == sign and abs(r[lo - 1]) > half:
        lo -= 1
    while hi < len(r) - 1 and np.sign(r[hi + 1]) == sign and abs(r[hi + 1]) > half:
        hi += 1
    bw = max(f[hi] - f[lo], f[i] * 0.2)
    return float(np.clip(f[i] / bw, 0.6, 5.0))


BOOST_Q_MAX = 1.4
BASS_BOOST_MAX = 3.0
CUT_Q_MAX = 6.0


def constrain(b: Band, lo: float, hi: float, max_boost: float, max_cut: float) -> None:
    """Keep a peaking band inside the engineer's rules (in place)."""
    b.gain = float(np.clip(b.gain, -max_cut, max_boost))
    if b.gain > 0:
        b.q = float(np.clip(b.q, 0.5, BOOST_Q_MAX))
        b.freq = float(np.clip(b.freq, lo * 2, hi / 1.3))      # an octave above the bass limit
        if b.freq < 150:
            b.gain = min(b.gain, BASS_BOOST_MAX)                # small drivers: excursion
    else:
        b.q = float(np.clip(b.q, 0.5, CUT_Q_MAX))
        b.freq = float(np.clip(b.freq, max(lo, 20.0), hi))


def fit(meas: np.ndarray, *, bass: float = 3.0, tilt: float = -0.8, strength: float = 0.75,
        n_peaks: int = 6, max_boost: float = 5.0, max_cut: float = 9.0,
        f: np.ndarray = GRID) -> tuple[Profile, dict]:
    target = target_curve(f, bass, tilt)
    m = normalize(meas, target, f)
    lo, hi = usable_range(m, target, f)
    inside = (f >= lo * 1.15) & (f <= hi)
    want = np.where(inside, (target - m) * strength, 0.0)

    bands: list[Band] = []
    if lo > 30:
        bands.append(Band("highpass", max(20.0, lo * 0.8), 0.71, 0.0))

    lf = np.log(f)

    def cost(bs: list[Band]) -> float:
        got = Profile(0.0, bs).response(f, preamp=False)
        err = (want - got)[inside]
        over = np.clip(got - max_boost, 0, None)       # punish boosts beyond the limit
        c = float(np.sqrt(np.mean(err ** 2)) + 2 * np.mean(over))
        for b in bs:
            if b.kind != "peaking":
                continue
            c += 0.03 * abs(b.gain)                    # EQ has to earn its place
            if b.gain > 0 and np.interp(np.log(b.freq), lf, want) < 0:
                c += 0.5 * b.gain                      # never boost where it needs a cut
        return c

    tail = (f >= 8000) & (f <= hi)
    if tail.any() and abs(float(np.mean(want[tail]))) > 1.0:
        bands.append(Band("highshelf", 8000.0, 0.7,
                          float(np.clip(np.mean(want[tail]), -4, min(4, max_boost)))))

    blocked = np.zeros(len(f), dtype=bool)        # spots a band could not fix
    placed = 0
    for _ in range(n_peaks * 3):
        if placed >= n_peaks:
            break
        resid = want - Profile(0.0, bands).response(f, preamp=False)
        resid = np.where(inside & ~blocked, resid, 0.0)
        i = int(np.argmax(np.abs(resid)))
        if abs(resid[i]) < 1.0:
            break
        nb = Band("peaking", float(f[i]), _width_q(resid, i, f), float(resid[i]))
        constrain(nb, lo, hi, max_boost, max_cut)
        before, snapshot = cost(bands), [Band(b.kind, b.freq, b.q, b.gain) for b in bands]
        trial = _refine(bands + [nb], cost, max_boost, max_cut, lo, hi)
        if cost(trial) < before - 0.05:
            bands, placed = trial, placed + 1
        else:                                     # not fixable here: skip this spot
            bands = snapshot
            blocked |= (f > f[i] / 2 ** (1 / 3)) & (f < f[i] * 2 ** (1 / 3))

    p = Profile(0.0, bands, note="auto-EQ")
    p.auto_preamp()
    info = {"range": (round(lo), round(hi)), "rms_before": round(float(
        np.sqrt(np.mean(((target - m) * strength)[inside] ** 2))), 2),
        "rms_after": round(float(np.sqrt(np.mean(
            (want - p.response(f, preamp=False))[inside] ** 2))), 2),
        "target": target, "normalized": m}
    return p, info


def _refine(bands: list[Band], cost, max_boost: float, max_cut: float,
            lo: float, hi: float) -> list[Band]:
    """Small pattern search over every peaking band's gain, frequency and Q."""
    best = cost(bands)
    steps = {"gain": 1.0, "freq": 2 ** (1 / 6), "q": 1.25}
    for _ in range(25):
        improved = False
        for b in bands:
            if b.kind != "peaking":
                continue
            for attr in ("gain", "freq", "q"):
                for direction in (1, -1):
                    old = getattr(b, attr)
                    st = steps[attr]
                    new = old + direction * st if attr == "gain" else old * st ** direction
                    setattr(b, attr, new)
                    saved = (b.gain, b.freq, b.q)
                    constrain(b, lo, hi, max_boost, max_cut)
                    c = cost(bands)
                    if c < best - 1e-4:
                        best, improved = c, True
                        break
                    b.gain, b.freq, b.q = saved
                    setattr(b, attr, old)
        if not improved:
            steps = {"gain": steps["gain"] / 2, "freq": steps["freq"] ** 0.5,
                     "q": steps["q"] ** 0.5}
            if steps["gain"] < 0.1:
                break
    for b in bands:
        b.gain, b.freq, b.q = round(b.gain, 1), round(b.freq), round(b.q, 2)
    return bands
