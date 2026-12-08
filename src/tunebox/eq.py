"""EQ bands, profiles and their frequency response.

The filters are the RBJ "Audio EQ Cookbook" biquads, the same ones PipeWire's builtin
``bq_*`` filter-chain plugins use, so the response computed here is what you hear.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

KINDS = ("peaking", "lowshelf", "highshelf", "highpass")
SR = 48000

# Fixed engine layout after the preamp slot (b0). Keeping the graph fixed means any profile
# that fits can be loaded into the running filter-chain live, with no restart and no gap.
LAYOUT = ["highpass", "lowshelf"] + ["peaking"] * 8 + ["highshelf"]
LIMITS = {k: LAYOUT.count(k) for k in KINDS}


@dataclass
class Band:
    kind: str
    freq: float
    q: float = 1.0
    gain: float = 0.0

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown band type {self.kind!r} (use one of {', '.join(KINDS)})")
        self.freq = float(min(max(self.freq, 1.0), 22000.0))
        self.q = float(min(max(self.q, 0.1), 20.0))
        self.gain = float(min(max(self.gain, -24.0), 24.0))

    def to_list(self) -> list:
        return [self.kind, round(self.freq, 1), round(self.q, 3), round(self.gain, 2)]

    @classmethod
    def from_any(cls, v: list | tuple | dict) -> Band:
        if isinstance(v, dict):
            return cls(v["kind"], v["freq"], v.get("q", 1.0), v.get("gain", 0.0))
        kind, freq, q, gain = v
        return cls(kind, freq, q, gain)


NEUTRAL = {
    "highpass": Band("highpass", 5.0, 0.71, 0.0),
    "lowshelf": Band("lowshelf", 100.0, 0.7, 0.0),
    "peaking": Band("peaking", 1000.0, 1.0, 0.0),
    "highshelf": Band("highshelf", 8000.0, 0.7, 0.0),
}


@dataclass
class Profile:
    preamp: float = 0.0
    bands: list[Band] = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> dict:
        return {"preamp": round(self.preamp, 2), "bands": [b.to_list() for b in self.bands],
                "note": self.note}

    @classmethod
    def from_dict(cls, d: dict) -> Profile:
        return cls(float(d.get("preamp", 0.0)), [Band.from_any(b) for b in d.get("bands", [])],
                   str(d.get("note", "")))

    def copy(self) -> Profile:
        return Profile.from_dict(self.to_dict())

    def response(self, f: np.ndarray, sr: int = SR, preamp: bool = True) -> np.ndarray:
        out = np.full(np.shape(f), self.preamp if preamp else 0.0, dtype=float)
        for b in self.bands:
            out += band_response(b, f, sr)
        return out

    def auto_preamp(self, headroom: float = 0.5) -> float:
        """Set the preamp so the loudest boost cannot clip."""
        f = np.geomspace(20, 20000, 400)
        peak = float(np.max(self.response(f, preamp=False)))
        self.preamp = round(-(max(peak, 0.0) + headroom), 1) if peak > 0 else 0.0
        return self.preamp

    def fits_layout(self) -> bool:
        return all(sum(b.kind == k for b in self.bands) <= LIMITS[k] for k in KINDS)


def coeffs(b: Band, sr: int = SR) -> tuple[float, ...]:
    f = min(b.freq, sr / 2 * 0.999)
    w0 = 2 * math.pi * f / sr
    cw, sw = math.cos(w0), math.sin(w0)
    a = 10 ** (b.gain / 40)
    alpha = sw / (2 * b.q)
    if b.kind == "peaking":
        return (1 + alpha * a, -2 * cw, 1 - alpha * a, 1 + alpha / a, -2 * cw, 1 - alpha / a)
    if b.kind == "highpass":
        return ((1 + cw) / 2, -(1 + cw), (1 + cw) / 2, 1 + alpha, -2 * cw, 1 - alpha)
    sq = 2 * math.sqrt(a) * alpha
    if b.kind == "lowshelf":
        return (a * ((a + 1) - (a - 1) * cw + sq), 2 * a * ((a - 1) - (a + 1) * cw),
                a * ((a + 1) - (a - 1) * cw - sq), (a + 1) + (a - 1) * cw + sq,
                -2 * ((a - 1) + (a + 1) * cw), (a + 1) + (a - 1) * cw - sq)
    # highshelf
    return (a * ((a + 1) + (a - 1) * cw + sq), -2 * a * ((a - 1) + (a + 1) * cw),
            a * ((a + 1) + (a - 1) * cw - sq), (a + 1) - (a - 1) * cw + sq,
            2 * ((a - 1) - (a + 1) * cw), (a + 1) - (a - 1) * cw - sq)


def band_response(b: Band, f: np.ndarray, sr: int = SR) -> np.ndarray:
    b0, b1, b2, a0, a1, a2 = coeffs(b, sr)
    z = np.exp(-1j * 2 * np.pi * np.asarray(f, dtype=float) / sr)
    h = (b0 + b1 * z + b2 * z * z) / (a0 + a1 * z + a2 * z * z)
    return 20 * np.log10(np.maximum(np.abs(h), 1e-12))


def slots(p: Profile) -> list[Band]:
    """Map a profile onto the fixed engine layout (unused slots get neutral bands)."""
    pools = {k: [b for b in p.bands if b.kind == k] for k in KINDS}
    out = []
    for kind in LAYOUT:
        out.append(pools[kind].pop(0) if pools[kind] else NEUTRAL[kind])
    extra = [k for k, v in pools.items() if v]
    if extra:
        raise ValueError(f"profile has too many {', '.join(extra)} bands for the engine "
                         f"(max {', '.join(f'{LIMITS[k]} {k}' for k in extra)})")
    return out


def slot_params(p: Profile | None) -> list[tuple[str, float]]:
    """Control values for the running filter-chain (``pw-cli set-param ... Props``)."""
    p = p or Profile()
    params = [("b0:Freq", 0.0), ("b0:Q", 1.0), ("b0:Gain", float(p.preamp))]
    for i, b in enumerate(slots(p), start=1):
        params += [(f"b{i}:Freq", b.freq), (f"b{i}:Q", b.q), (f"b{i}:Gain", b.gain)]
    return params
