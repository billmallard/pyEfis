#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""RENDER1: the record's tables from bench.py's JSON runs.

    python3 tools/render1/make_tables.py <runs dir> [<runs dir> ...] > tables.md

One table per bench and scene. Every row is a variant; the numbers are the
worst repeat for the frame rate (DSP3j's rule) and the mean of the repeats for
the costs. "GUI ms/frame" is GUI-thread busy time per delivered frame;
"ceiling" is 1000 / that, the rate the GUI thread alone would allow (a
projection, not a measurement: the GPU or a render thread may stop it first).
"""

import collections
import glob
import json
import os
import re
import sys

SCENES = [("one", 1, 60.0, "One instrument (432x425), asked for 60/s"),
          ("full", 1, 30.0, "Full window (1920x1200, six instruments), asked for 30/s"),
          ("full", 1, 60.0, "Full window, asked for 60/s"),
          ("full", 2, 30.0, "Two windows (1920x1200 + 1920x1080, twelve instruments), asked for 30/s")]
ORDER = ["sys-widget", "sys-widget-gl", "sys-dev-hsi", "sys-cxx", "sys-cxx-threads", "new-widget",
         "new-dev-hsi", "new-quick-painted", "new-quick-sg", "new-quick-sg-vk", "new-quick-widget", "new-rhi", "new-rhi-vk",
         "new-skia", "new-wgpu"]


def bench_of(rec):
    return "Pi 5" if rec.get("platform") == "wayland" or "aarch64" in rec.get("host", "") or \
        rec.get("host") == "pyefis" else "Beelink"


def variant_of(label):
    return re.sub(r"-(one|full)-w\d-\d+hz-r\d+$", "", label)


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def f(x, nd=1):
    return "-" if x is None else ("%.*f" % (nd, x))


def main(dirs):
    runs = collections.defaultdict(list)
    for d in dirs:
        for p in sorted(glob.glob(os.path.join(d, "*.json"))):
            try:
                r = json.load(open(p))
            except ValueError:
                continue
            key = (bench_of(r), r["layout"], r["windows"], float(r["hz"]), variant_of(r["label"]))
            runs[key].append(r)
    failed = collections.defaultdict(list)
    for d in dirs:
        for p in sorted(glob.glob(os.path.join(d, "*.log"))):
            if not os.path.exists(p[:-4] + ".json"):
                lines = [ln for ln in open(p, errors="replace").read().splitlines() if ln.strip()]
                failed[os.path.basename(p)[:-4]] = lines[-1][:160] if lines else "(empty log)"
    for bench in ("Pi 5", "Beelink"):
        for layout, wins, hz, title in SCENES:
            rows = [(v, runs.get((bench, layout, wins, hz, v))) for v in ORDER]
            rows = [(v, rs) for v, rs in rows if rs]
            if not rows:
                continue
            print("### %s: %s\n" % (bench, title))
            print("| Variant | Qt | frames/s (worst) | GUI busy ms/s | GUI ms/frame | ceiling /s | GUI CPU ms/s "
                  "| other threads ms/s | cores | GPU busy % | compositor CPU ms/s | n |")
            print("|---|---|---|---|---|---|---|---|---|---|---|---|")
            for v, rs in rows:
                fps = min(r["frames_s_min"] for r in rs)
                busy = mean([r["gui_busy_ms_s"] for r in rs])
                per = mean([r["gui_busy_ms_per_frame"] for r in rs])
                other = mean([sum(t["cpu_ms_s"] for t in r["threads"] if not t["gui"]) for r in rs])
                top = collections.Counter()
                for r in rs:
                    for t in r["threads"]:
                        if not t["gui"]:
                            top[re.sub(r"[0-9]+$", "#", t["name"])] += t["cpu_ms_s"] / len(rs)
                tops = ", ".join("%s %.0f" % (k, c) for k, c in top.most_common(2) if c >= 5)
                gpu = mean([max(r["gpu_busy_pct"].values()) if r["gpu_busy_pct"] else None for r in rs])
                print("| %s | %s | %s | %s | %s | %s | %s | %s%s | %s | %s | %s | %d |" % (
                    v, rs[0]["qt_runtime"], f(fps), f(busy), f(per, 2),
                    f(1000.0 / per if per else None, 0), f(mean([r["gui_cpu_ms_s"] for r in rs])),
                    f(other, 0), " (%s)" % tops if tops else "", f(mean([r["proc_cpu_cores"] for r in rs]), 2),
                    f(gpu), f(mean([r["compositor_cpu_ms_s"] for r in rs])), len(rs)))
            print()
    if failed:
        print("### Runs that produced no record\n")
        print("| Run | Last log line |")
        print("|---|---|")
        for k, v in sorted(failed.items()):
            print("| %s | `%s` |" % (k, v.replace("|", "/")))
        print()


if __name__ == "__main__":
    main(sys.argv[1:])
