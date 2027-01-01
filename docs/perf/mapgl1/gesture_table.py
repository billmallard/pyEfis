#!/usr/bin/env python3
"""MAPGL1 (AER-9468): the gesture table from gesture.py outputs.

    python3 gesture_table.py <dir with dev-std.json, gl-std.json, ...>
"""
import json
import os
import sys

top = sys.argv[1]
print("| Gesture | Style | Tree | GUI CPU ms/s | Process CPU ms/s | Map paint ms/s (wall) | Map paint CPU ms/s | Map paints/s | ms a paint | GL child ms/s |")
print("|---|---|---|---|---|---|---|---|---|---|")
for sc in ("pinch", "pan", "rotate"):
    for n in ("dev-std", "gl-std", "dev-vfr", "gl-vfr", "gls-vfr"):
        p = os.path.join(top, n + ".json")
        if not os.path.exists(p):
            continue
        j = json.load(open(p))
        rs = [r for r in j["runs"] if r["scenario"] == sc]
        def f(k, fmt="%.0f"):
            v = [r.get(k) for r in rs if r.get(k) is not None]
            if not v: return "-"
            lo, hi = min(v), max(v)
            return fmt % lo if lo == hi else (fmt + "-" + fmt) % (lo, hi)
        tree = {"dev": "dev", "gl": "prototype", "gls": "prototype, gl_smooth"}[n.split("-")[0]]
        print("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (sc, j["style"], tree, f("gui_cpu_ms_s"), f("proc_cpu_ms_s"),
              f("map_paint_ms_s"), f("map_paint_cpu_ms_s"), f("map_paints_s", "%.1f"), f("map_ms_a_paint", "%.1f"), f("gl_paint_ms_s")))
