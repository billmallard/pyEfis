#!/usr/bin/env python3
"""SVSTEX1 (AER-9538): the Pi table of README.md from the run directories.

    python3 docs/perf/svstex1/tables.py <round 1 runs> <round 2 runs> > docs/perf/svstex1/tables.md

GPUSPLIT1's per-run numbers (make_tables.run_numbers: SVS frames a second, the
V3D trace's union of the queues, GPU clock, temperature, throttle flags), every
run listed, then each configuration's mean and range. "ms/frame" is pyEfis's
GPU ms per second over SVS frames per second.
"""
import glob
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "gpusplit1"))
import make_tables as mt  # noqa: E402

ORDER = ("pi5-dev", "pi5-tex", "pi5-lat", "pi5-skip", "pi5-notex")
NAME = {"pi5-dev": "dev (hashed noise)", "pi5-tex": "lattice texture (`ebfe32cf`)",
        "pi5-lat": "lattice texture (`ebfe32cf`)",
        "pi5-skip": "lattice texture, faded octaves' reads skipped (`95f31a8d`)",
        "pi5-notex": "texture off (`terrain_texture: 0`, on dev)"}


def main(*roots):
    for k, root in enumerate(roots):
        if k:
            print()
        print("### Round %d\n" % (k + 1))
        table(root)


def table(root):
    runs = [mt.run_numbers(d) for d in sorted(glob.glob(os.path.join(root, "pi5-*")))
            if not os.path.basename(d).startswith(("pi5-smoke", "pi5-cap"))]
    runs = [r for r in runs if r and r.get("trace")]
    print("| Run | SVS/s | GPU busy ms/s (union) | GPU ms/frame | GPU MHz | Temp C | Throttle flag |")
    print("|---|---|---|---|---|---|---|")
    for r in runs:
        print("| %s | %.1f | %.0f | %.2f | %s | %s | %s |" % (
            r["dir"], r["svs_fps"], r["gpu_ms_s"], r["ms_per_frame"], r["gpu_mhz"],
            r["temp_c"], r["throttled_any"]))
    print()
    print("| Configuration | Repeats | SVS/s | GPU ms/frame (range) | Saving against dev |")
    print("|---|---|---|---|---|")
    base = None
    for cfg in ORDER:
        rs = [r for r in runs if r["config"] == cfg]
        if not rs:
            continue
        ms = [r["ms_per_frame"] for r in rs]
        m = statistics.mean(ms)
        if cfg == "pi5-dev":
            base = m
        save = "-" if cfg == "pi5-dev" or base is None else "%.1f" % (base - m)
        print("| %s | %d | %.1f | %.1f (%.1f-%.1f) | %s |" % (
            NAME[cfg], len(rs), statistics.mean(r["svs_fps"] for r in rs), m, min(ms), max(ms), save))


if __name__ == "__main__":
    main(*sys.argv[1:])
