#!/usr/bin/env python3
"""SVSMSAA1 (AER-9539): the tables of README.md from the Pi run directories.

    python3 docs/perf/svsmsaa1/make_tables.py <pi runs dir>/pi5-* \
        --json docs/perf/svsmsaa1/summary.json > docs/perf/svsmsaa1/tables.md

GPUSPLIT1's parser (docs/perf/gpusplit1/make_tables.py) per run: the SVS frame
rate, pyEfis's GPU time from the V3D job trace (union of the queues), the GPU
clock and throttle flags. With the split on, the SVS's single-sample target is
its own render job, so the job-kind table times it directly.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "gpusplit1"))
import make_tables as gs  # noqa: E402

ORDER = ("pi5-base", "pi5-split", "pi5-split-fxaa", "pi5-msaa1",
         "pi5-x-base-aiover", "pi5-x-split-aiover", "pi5-x-msaa1-aiover")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    dirs = [d for d in a.dirs if not os.path.basename(d).startswith(("pi5-smoke", "pi5-cap"))]
    rows = gs.group(sorted(dirs))
    gs.table_runs(rows, "Pi 5, 1920x1200")
    gs.table_kinds(rows, "Pi 5, 1920x1200", ORDER)
    base = rows.get("pi5-base")
    if base:
        print("\n### Saving against dev\n")
        print("| Config | SVS/s | ms per frame | saves (ms per frame) |")
        print("|---|---|---|---|")
        for c in ORDER:
            r = rows.get(c)
            if r and r["ms_per_frame"] is not None:
                print("| %s | %s | %s | %s |" % (c, gs.f(r["svs_fps"]), gs.f(r["ms_per_frame"], 2),
                                                 "-" if c == "pi5-base" else
                                                 gs.f(base["ms_per_frame"] - r["ms_per_frame"], 2)))
    if a.json:
        json.dump({"pi5": rows}, open(a.json, "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
