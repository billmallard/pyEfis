#!/usr/bin/env python3
"""Ground tracks from engine_flight.py's logs, coloured by FPLAPR, dev against
this branch. python plot_tracks.py LOGDIR OUT.png"""
import json, math, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D

CASES = [("KABQ_H03-Z_TNTOE", "KABQ H03-Z via TNTOE: ends in an RF", "GERNL"),
         ("C29_S28_MSN", "C29 S28 via MSN: procedure turn at the FAF", "MSN"),
         ("0B8_VOR-A_FLIBB", "0B8 VOR-A via FLIBB: hold at the FAF", "GON")]
COLOURS = {0: "#a3a39b", 1: "#2a78d6", 2: "#eb6834"}
NAMES = {0: "no approach (FPLAPR 0)", 1: "armed (1)", 2: "active, LNAV (2)"}
logdir, out = sys.argv[1], sys.argv[2]
fig, axes = plt.subplots(len(CASES), 2, figsize=(12, 4.2 * len(CASES)))
for row, (name, title, faf) in enumerate(CASES):
    for col, tag in enumerate(("_dev", "")):
        ax = axes[row][col]
        log = [json.loads(l) for l in open(f"{logdir}/{name}{tag}.jsonl")]
        lat0 = log[-1]["lat"]; lon0 = log[-1]["lon"]
        k = math.cos(math.radians(lat0))
        xy = [((r["lon"] - lon0) * 60 * k, (r["lat"] - lat0) * 60) for r in log]
        segs = [[xy[i], xy[i + 1]] for i in range(len(xy) - 1)]
        lc = LineCollection(segs, colors=[COLOURS[r["apr"]] for r in log[:-1]], linewidths=2)
        ax.add_collection(lc)
        ax.autoscale(); ax.set_aspect("equal")
        fx = next((xy[i] for i, r in enumerate(log) if r["faf_nm"] is not None and r["faf_nm"] < 0.1), None)
        if fx is None:
            # dev has no FAF: mark the fix from the branch's log
            b = [json.loads(l) for l in open(f"{logdir}/{name}.jsonl")]
            j = min(range(len(b)), key=lambda i: b[i]["faf_nm"])
            fx = ((b[j]["lon"] - lon0) * 60 * k, (b[j]["lat"] - lat0) * 60)
        ax.plot(*fx, marker="^", ms=9, color="#1a1a19", ls="none")
        ax.annotate(faf, fx, textcoords="offset points", xytext=(8, 6), color="#1a1a19")
        ax.set_title(("dev: " if tag else "this branch: ") + title, fontsize=9, color="#1a1a19")
        ax.set_xlabel("nm east of the end point", fontsize=8, color="#55554f")
        ax.set_ylabel("nm north", fontsize=8, color="#55554f")
        ax.tick_params(labelsize=7, colors="#55554f")
        ax.grid(color="#e4e3dc", lw=0.5)
        for s in ax.spines.values(): s.set_color("#c3c2b7")
handles = [Line2D([], [], color=COLOURS[v], lw=3, label=NAMES[v]) for v in (0, 1, 2)]
handles.append(Line2D([], [], marker="^", color="#1a1a19", ls="none", label="the FAF"))
fig.legend(handles=handles, loc="upper center", ncol=4, frameon=False, fontsize=9)
fig.tight_layout(rect=(0, 0, 1, 0.97))
fig.savefig(out, dpi=110)
