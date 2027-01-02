#!/usr/bin/env python3
"""QUICK4 (AER-9718): the results table from raw-pi5.tgz's runs/.

Times are CLOCK_BOOTTIME seconds from the injection.  ``kill`` is the
supervisor's own record (fm-state.json); ``back`` is the restarted
process's first presented frame (stand-in) or, for pyefis-stop, read off
the grabs (README).

  python3 make_tables.py RUNS_DIR
"""
import json
import os
import sys

CASES = ["widget-render", "quick-render", "widget-gpu", "widget-gpu-5000",
         "quick-gpu-1000", "quick-gpu-2000", "quick-gpu-3000", "quick-gpu",
         "pyefis-stop"]
LAYERS = {"widget-gpu": 4000, "quick-gpu": 4000}


def row(runs, c):
    d = os.path.join(runs, c)
    ev = [ln.split() for ln in open(os.path.join(d, "events.log"))]
    inj = [float(e[0]) for e in ev if "INJECT" in e][0]
    kind = " ".join(e for e in [x for x in ev if "INJECT" in x][0][-1:])
    pid0 = ev[0][1]
    sw = [float(e[0]) for e in ev if len(e) > 2 and e[2] == "SWAP" and e[1] == pid0]
    gaps = [b - a for a, b in zip([inj] + sw, sw)]
    back = [float(e[0]) - inj for e in ev
            if len(e) > 2 and e[2] == "FIRST_FRAME" and e[1] != pid0]
    st = json.load(open(os.path.join(d, "fm-state.json")))
    kills = [k for k in st.get("kills", []) if k >= inj]
    kill = "%.2f" % (kills[0] - inj) if kills else "none"
    layers = c.rsplit("-", 1)[1] if c[-1].isdigit() else LAYERS.get(c, "")
    frames = ""
    if "gpu" in c and c[-1].isdigit():     # run 2 logs every SWAP
        frames = "%d; longest gap %.2f s" % (len(sw), max(gaps)) if sw else "0"
    elif "gpu" in c and not c[-1].isdigit():  # run 1: no SWAP log, use the counts
        n = sum(int(e[3]) for e in ev if len(e) > 3 and e[2] == "FRAMES"
                and e[1] == pid0 and float(e[0]) > inj + 1.5)
        frames = "%d (counted; no per-frame log in run 1)" % n
    stats = json.load(open(os.path.join(d, "frame_monitor_stats.json"))) \
        if os.path.exists(os.path.join(d, "frame_monitor_stats.json")) else {}
    gap = "%.2f" % stats["max_gap_s"] if "max_gap_s" in stats else "-"
    return "| %s | %s %s | %s | %s | %s | %s |" % (
        c, kind, layers, frames, gap, kill, "%.2f" % back[0] if back else "-")


def main():
    runs = sys.argv[1]
    print("| Case | Injection | Frames presented after it (gpu) | Longest kick gap in the stats file (s) "
          "| Killed at (s) | Back at (s) |")
    print("|---|---|---|---|---|---|")
    for c in CASES:
        print(row(runs, c))


if __name__ == "__main__":
    main()
