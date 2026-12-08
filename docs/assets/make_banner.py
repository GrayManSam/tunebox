"""Draw the README banner: a speaker, its measured response, and the response with tunebox's EQ.

Run from the repository root: python3 docs/assets/make_banner.py [OUT.svg]
The curves are computed with tunebox's own filters and auto-EQ, from a synthetic small speaker
(boomy around 120 Hz, recessed presence), so the picture shows what the tool really does.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from tunebox.autoeq import fit, normalize, target_curve  # noqa: E402
from tunebox.eq import Band, Profile  # noqa: E402
from tunebox.measure import GRID  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else "docs/assets/banner.svg"
BG, PANEL, EDGE, INK, DIM = "#1f1e1d", "#262523", "#3a3835", "#f0eee6", "#a3a09a"
YELLOW, GREEN, CYAN, ACCENT = "#e3b341", "#5fa87c", "#56b6c2", "#d97757"

speaker = Profile(0, [Band("highpass", 62, 0.9), Band("peaking", 120, 1.1, 7.5),
                      Band("peaking", 420, 0.9, 2.5), Band("peaking", 3800, 0.7, -6.5),
                      Band("peaking", 1400, 3.0, -2.0), Band("highshelf", 12000, 0.7, -4)])
meas = speaker.response(GRID) + 0.8 * np.sin(np.log(GRID) * 7.0)          # a little room ripple
target = target_curve(GRID)
prof, _ = fit(meas, strength=1.0)
norm = normalize(meas, target)
fixed = norm + prof.response(GRID, preamp=False)

X0, X1, Y0, Y1 = 440, 716, 40, 160                                         # graph box
F0, F1, DB0, DB1 = 40.0, 18000.0, -9.0, 10.0


def path(db: np.ndarray) -> str:
    m = (GRID >= F0) & (GRID <= F1)
    xs = X0 + (np.log(GRID[m]) - np.log(F0)) / (np.log(F1) - np.log(F0)) * (X1 - X0)
    ys = Y1 - (np.clip(db[m], DB0, DB1) - DB0) / (DB1 - DB0) * (Y1 - Y0)
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in zip(xs, ys, strict=True))


grid = []
for f, label in ((100, "100"), (1000, "1k"), (10000, "10k")):
    x = X0 + (np.log(f) - np.log(F0)) / (np.log(F1) - np.log(F0)) * (X1 - X0)
    grid.append(f'<line x1="{x:.1f}" y1="{Y0}" x2="{x:.1f}" y2="{Y1}" stroke="{EDGE}"/>'
                f'<text x="{x:.1f}" y="{Y1 + 16}" text-anchor="middle" fill="{DIM}" '
                f'font-size="11">{label}</text>')
zero = Y1 - (0 - DB0) / (DB1 - DB0) * (Y1 - Y0)

svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="760" height="200" viewBox="0 0 760 200" role="img" aria-label="tunebox: a speaker's boomy, uneven measured response (yellow) becomes smooth and even with tunebox's EQ (green), close to the target (dashed)">
  <rect width="760" height="200" rx="18" fill="{BG}"/>
  <g font-family="ui-monospace, SFMono-Regular, Menlo, monospace">
    <!-- speaker -->
    <rect x="36" y="52" width="56" height="88" rx="11" fill="{PANEL}" stroke="{EDGE}" stroke-width="2"/>
    <circle cx="64" cy="74" r="8" fill="{BG}" stroke="{DIM}" stroke-width="2"/>
    <circle cx="64" cy="74" r="3" fill="{DIM}"/>
    <circle cx="64" cy="112" r="18" fill="{BG}" stroke="{DIM}" stroke-width="2"/>
    <circle cx="64" cy="112" r="7" fill="{EDGE}" stroke="{DIM}" stroke-width="2"/>
    <path d="M104 80 q11 16 0 32" fill="none" stroke="{ACCENT}" stroke-width="3" stroke-linecap="round"/>
    <path d="M115 72 q18 24 0 48" fill="none" stroke="{ACCENT}" stroke-width="3" stroke-linecap="round" opacity="0.7"/>
    <path d="M126 64 q26 32 0 64" fill="none" stroke="{ACCENT}" stroke-width="3" stroke-linecap="round" opacity="0.4"/>
    <!-- wordmark -->
    <text x="170" y="94" fill="{INK}" font-size="38" font-weight="700">tunebox</text>
    <text x="172" y="122" fill="{DIM}" font-size="12.5">measure · auto-EQ · tune live</text>
    <text x="172" y="141" fill="{DIM}" font-size="12.5">switch outputs · PipeWire</text>
    <!-- graph -->
    <rect x="{X0 - 12}" y="{Y0 - 14}" width="{X1 - X0 + 24}" height="{Y1 - Y0 + 40}" rx="10" fill="{PANEL}" stroke="{EDGE}"/>
    {''.join(grid)}
    <line x1="{X0}" y1="{zero:.1f}" x2="{X1}" y2="{zero:.1f}" stroke="{EDGE}" stroke-dasharray="2 4"/>
    <path d="{path(target)}" fill="none" stroke="{DIM}" stroke-width="1.5" stroke-dasharray="5 5"/>
    <path d="{path(norm)}" fill="none" stroke="{YELLOW}" stroke-width="2.5" stroke-linejoin="round"/>
    <path d="{path(fixed)}" fill="none" stroke="{GREEN}" stroke-width="3" stroke-linejoin="round"/>
    <g font-size="11">
      <rect x="{X0 + 4}" y="{Y0 - 4}" width="10" height="3" fill="{YELLOW}"/><text x="{X0 + 20}" y="{Y0}" fill="{DIM}">measured</text>
      <rect x="{X0 + 84}" y="{Y0 - 4}" width="10" height="3" fill="{GREEN}"/><text x="{X0 + 100}" y="{Y0}" fill="{DIM}">with EQ</text>
      <rect x="{X0 + 160}" y="{Y0 - 4}" width="10" height="3" fill="{DIM}"/><text x="{X0 + 176}" y="{Y0}" fill="{DIM}">target</text>
    </g>
  </g>
</svg>
"""
Path(OUT).write_text(svg)
print(f"wrote {OUT}")
