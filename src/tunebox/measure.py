"""In-room measurement with an exponential (Farina) log sweep.

Why a sweep and not music: USB speakers run on their own clock, so against the computer's mic
the two signals drift apart by milliseconds over a song. That destroys the phase a
music-based transfer function needs above ~1 kHz. Sweep deconvolution only needs magnitude
and a few seconds, so drift does not matter.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .config import atomic_write

SR = 48000
GRID = np.geomspace(20, 20000, 241)        # 1/24-octave points


@dataclass
class Sweep:
    signal: np.ndarray
    inverse: np.ndarray
    seconds: float


def make_sweep(seconds: float = 6.0, f1: float = 25.0, f2: float = 20000.0,
               level_db: float = -18.0, sr: int = SR) -> Sweep:
    t = np.arange(int(seconds * sr)) / sr
    k = seconds / np.log(f2 / f1)
    s = np.sin(2 * np.pi * f1 * k * (np.exp(t / k) - 1))
    fade = int(0.05 * sr)
    w = np.ones_like(s)
    w[:fade] = np.hanning(2 * fade)[:fade]
    w[-fade:] = np.hanning(2 * fade)[fade:]
    s *= w * 10 ** (level_db / 20)
    inv = s[::-1] * np.exp(-t / k)            # amplitude-compensated time-reversed sweep
    return Sweep(s, inv, seconds)


def deconvolve(rec: np.ndarray, sw: Sweep) -> np.ndarray:
    n = 1 << int(np.ceil(np.log2(len(rec) + len(sw.inverse))))
    return np.fft.irfft(np.fft.rfft(rec, n) * np.fft.rfft(sw.inverse, n), n)


def ir_response(ir: np.ndarray, sr: int = SR, window_ms: float = 250.0) -> np.ndarray:
    """Magnitude (dB) on GRID from the impulse response: direct sound + early room."""
    pk = int(np.argmax(np.abs(ir)))
    seg = ir[max(pk - int(0.002 * sr), 0): pk + int(window_ms / 1000 * sr)]
    seg = seg * np.hanning(2 * len(seg))[len(seg):]
    nfft = 1 << 16
    spec = np.abs(np.fft.rfft(seg, nfft)) ** 2
    f = np.fft.rfftfreq(nfft, 1 / sr)
    return smooth(f, 10 * np.log10(np.maximum(spec, 1e-20)), GRID, 1 / 6)


def smooth(f: np.ndarray, db: np.ndarray, grid: np.ndarray, frac: float) -> np.ndarray:
    """Fractional-octave power smoothing onto ``grid``."""
    p = 10 ** (db / 10)
    out = np.empty(len(grid))
    half = 2 ** (frac / 2)
    for i, c in enumerate(grid):
        m = (f >= c / half) & (f < c * half)
        out[i] = 10 * np.log10(p[m].mean()) if m.any() else np.nan
    if np.isnan(out).any():
        good = ~np.isnan(out)
        out = np.interp(np.log(grid), np.log(grid[good]), out[good])
    return out


def load_cal(path: str | Path) -> np.ndarray:
    """Mic calibration file: lines "freq dB" (UMIK/REW style); returns dB on GRID."""
    pts = []
    for line in Path(path).read_text(errors="replace").splitlines():
        parts = line.replace(",", " ").split()
        try:
            pts.append((float(parts[0]), float(parts[1])))
        except (ValueError, IndexError):
            continue
    if len(pts) < 2:
        raise ValueError(f"no calibration data in {path}")
    f, d = np.array(sorted(pts)).T
    return np.interp(np.log(GRID), np.log(f), d)


def _record(source: str, nbytes: int) -> subprocess.Popen:
    return subprocess.Popen(
        ["sh", "-c", f'parec -d "$1" --format=float32le --rate={SR} --channels=1 --raw '
         f'--latency-msec=10 | head -c {int(nbytes)}', "parec", source],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


def _play(sink: str, mono: np.ndarray) -> None:
    stereo = np.repeat(mono.astype(np.float32)[:, None], 2, axis=1).tobytes()
    subprocess.run(["pacat", "-p", f"--device={sink}", "--format=float32le", f"--rate={SR}",
                    "--channels=2", "--raw", "--latency-msec=50"], input=stereo, check=True)


def mic_level(source: str, seconds: float = 1.0) -> tuple[float, float]:
    """(rms, peak) in dBFS of the mic as it is right now (room noise floor)."""
    p = _record(source, int(SR * seconds) * 4)
    a = np.frombuffer(p.communicate()[0], np.float32).astype(float)
    if not a.size:
        return -200.0, -200.0
    return (float(20 * np.log10(np.sqrt((a ** 2).mean()) + 1e-10)),
            float(20 * np.log10(np.abs(a).max() + 1e-10)))


@dataclass
class Result:
    db: np.ndarray                              # in-room magnitude on GRID (dB, arbitrary ref)
    runs: list[np.ndarray] = field(default_factory=list)
    mic_peak: float = -200.0
    noise: float = -200.0

    @property
    def spread(self) -> float:
        """Median run-to-run difference 80 Hz-10 kHz (dB): low = trustworthy."""
        if len(self.runs) < 2:
            return 0.0
        m = (GRID > 80) & (GRID < 10000)
        return float(np.median(np.abs(self.runs[0][m] - self.runs[-1][m])))


def measure(sink: str, source: str, level_db: float = -18.0, runs: int = 2,
            seconds: float = 6.0, cal: np.ndarray | None = None) -> Result:
    """Play ``runs`` sweeps straight into the hardware ``sink`` (no EQ) and record ``source``."""
    noise = mic_level(source, 0.5)[0]
    sw = make_sweep(seconds, level_db=level_db)
    pad = np.zeros(int(1.5 * SR))
    play = np.concatenate([pad[: SR // 2], sw.signal, pad])
    nbytes = (len(play) + SR) * 4
    out, peak = [], -200.0
    for _ in range(runs):
        rec = _record(source, nbytes)
        _play(sink, play)
        y = np.frombuffer(rec.communicate()[0], np.float32).astype(float)
        if not y.size or not np.any(y):
            raise RuntimeError("the microphone recorded pure silence (muted, or a hardware "
                               "privacy switch is off?)")
        peak = max(peak, float(20 * np.log10(np.abs(y).max() + 1e-10)))
        out.append(ir_response(deconvolve(y, sw)))
    if cal is not None:
        out = [r - cal for r in out]
    return Result(np.mean(out, axis=0), out, peak, noise)


def save(result: Result, path: Path, meta: dict) -> None:
    atomic_write(path, json.dumps({**meta, "freq": [round(float(f), 2) for f in GRID],
                                   "db": [round(float(d), 2) for d in result.db],
                                   "spread": round(result.spread, 2),
                                   "mic_peak": round(result.mic_peak, 1),
                                   "noise": round(result.noise, 1)}, indent=1))


def load(path: Path) -> np.ndarray:
    d = json.loads(Path(path).read_text())
    return np.interp(np.log(GRID), np.log(np.array(d["freq"])), np.array(d["db"]))
