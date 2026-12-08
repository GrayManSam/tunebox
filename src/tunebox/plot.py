"""Frequency-response chart drawn with Unicode braille, as a Rich ``Text``."""

from __future__ import annotations

import numpy as np
from rich.text import Text

TICKS = [(50, "50"), (100, "100"), (200, "200"), (500, "500"), (1000, "1k"), (2000, "2k"),
         (5000, "5k"), (10000, "10k")]
DOTS = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))   # braille bit per (row, col)


def chart(series: list[tuple[np.ndarray, np.ndarray, str, str]], width: int = 72,
          height: int = 14, ylim: tuple[float, float] = (-15.0, 15.0),
          f_range: tuple[float, float] = (20.0, 20000.0)) -> Text:
    """series: (freqs, dB, style, label). Later series draw on top."""
    width, height = max(width - 6, 20), max(height - 2, 6)
    pw, ph = width * 2, height * 4                     # braille pixel grid
    lo, hi = np.log10(f_range[0]), np.log10(f_range[1])
    ymin, ymax = ylim
    cells = [[0] * width for _ in range(height)]
    owner: list[list[str | None]] = [[None] * width for _ in range(height)]
    xs = 10 ** np.linspace(lo, hi, pw)
    zero = int(round((ymax - 0) / (ymax - ymin) * (ph - 1)))
    for (f, db, style, _label) in series:
        y = np.interp(np.log10(xs), np.log10(f), db)
        rows = np.clip(np.round((ymax - y) / (ymax - ymin) * (ph - 1)), 0, ph - 1).astype(int)
        prev = None
        for x, r in enumerate(rows):
            span = [r] if prev is None else range(min(prev, r), max(prev, r) + 1)
            for rr in span:
                cy, cx = rr // 4, x // 2
                cells[cy][cx] |= DOTS[rr % 4][x % 2]
                owner[cy][cx] = style
            prev = r
    out = Text()
    for cy in range(height):
        yv = ymax - (cy * 4) / (ph - 1) * (ymax - ymin)
        label = f"{yv:+4.0f} " if cy % 2 == 0 else "     "
        out.append(label, style="dim")
        for cx in range(width):
            v = cells[cy][cx]
            if v:
                out.append(chr(0x2800 + v), style=owner[cy][cx] or "")
            elif cy == zero // 4:
                out.append("·", style="grey30")
            else:
                out.append(" ")
        out.append("\n")
    axis = [" "] * width
    for f, name in TICKS:
        x = int((np.log10(f) - lo) / (hi - lo) * (width - 1))
        for i, ch in enumerate(name):
            if 0 <= x + i < width:
                axis[x + i] = ch
    out.append("     " + "".join(axis) + "\n", style="dim")
    legend = Text("     ")
    for (_f, _db, style, label) in series:
        legend.append("⣿ ", style=style)
        legend.append(f"{label}   ", style="dim")
    out.append_text(legend)
    return out
