#!/usr/bin/env python3
"""GPUSPLIT1: the pixel-count curve (captures/pixel-curve.png) from summary.json.

    python3 docs/perf/gpusplit1/pixel_chart.py docs/perf/gpusplit1/summary.json docs/perf/gpusplit1/captures/pixel-curve.png
"""
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

s = json.load(open(sys.argv[1]))["pi5"]
MPX = [(1280 * 800, "1280x800"), (1600 * 1000, "1600x1000"), (1920 * 1200, "1920x1200")]
SERIES = [("Whole frame (dev)", ["pi5-size1280", "pi5-size1600", "pi5-base"], "#2a78d6"),
          ("SVS switched off", ["pi5-size1280-off-svs", "pi5-size1600-off-svs", "pi5-off-svs"], "#eb6834")]
INK, MUTED = "#0b0b0b", "#52514e"
fig, ax = plt.subplots(figsize=(7.5, 4.6), dpi=130)
fig.patch.set_facecolor("#fcfcfb")
ax.set_facecolor("#fcfcfb")
x = np.array([m / 1e6 for m, _ in MPX])
for name, cfgs, col in SERIES:
    y = np.array([s[c]["ms_per_frame"] for c in cfgs])
    b, a = np.polyfit(x, y, 1)
    xx = np.linspace(0, 2.5, 50)
    ax.plot(xx, a + b * xx, color=col, lw=1, ls=":", alpha=0.8)
    ax.plot(x, y, color=col, lw=2, marker="o", ms=8, markeredgecolor="#fcfcfb", markeredgewidth=2)
    ax.annotate("%s: %.1f ms + %.1f ms per Mpx" % (name, a, b), (x[-1], y[-1]), xytext=(-8, 10),
                textcoords="offset points", ha="right", color=INK, fontsize=9)
ax.axhline(1000 / 30, color=MUTED, lw=1, ls="--")
ax.text(0.05, 1000 / 30 + 0.8, "30 frames/s: 33.3 ms", color=MUTED, fontsize=9)
ax.set_xticks(x, ["%s\n%.2f Mpx" % (lbl, m / 1e6) for m, lbl in MPX], fontsize=8, color=MUTED)
ax.set_xlim(0, 2.5)
ax.set_ylim(0, 52)
ax.set_ylabel("pyEfis GPU ms per SVS frame", color=MUTED, fontsize=9)
ax.set_title("Pi 5: GPU time per frame against window size (same field of view)", color=INK,
             fontsize=10, loc="left")
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
for sp in ("left", "bottom"):
    ax.spines[sp].set_color("#c3c2b7")
ax.tick_params(colors=MUTED, labelsize=8)
ax.grid(axis="y", color="#e6e5e0", lw=0.8)
fig.tight_layout()
fig.savefig(sys.argv[2])
