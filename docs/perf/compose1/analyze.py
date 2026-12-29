#!/usr/bin/env python3
"""COMPOSE1 (AER-9371, pyEfis#1097): every number in README.md, from the runs.

    python3 analyze.py <runs dir> > analysis.txt

Reads, under <runs dir>:
  pi5-1win-r*         rates (tools/dual_display_bench.py summarize)
  pi5-attrib-1win-r*  the compose row (dual_display_bench.py attrib)
  pi5-perf-1win       perf.folded (perf.sh, fold.py): where the compose's CPU goes
  pi5-region-1win     journal1.txt with qt.qpa.backingstore debug: each compose's region
  pi5-geom-1win       probe1.jsonl.geom.json (geom.py): widget rectangles and paints/s
  pi5-comptime-1win   probe1.jsonl.comptime.jsonl (comptime.py): ms per compose by region
"""
import collections
import glob
import io
import json
import os
import re
import statistics as S
import sys
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "tools"))
import dual_display_bench as ddb  # noqa: E402

WINDOW_PX = 1920 * 1200
COMPOSE = "QPlatformBackingStore::rhiFlush"


def bbox_px(region):
    """Pixels in the bounding box of one of Qt's QRegion debug strings."""
    if region is None:
        return None
    if "null" in region:
        return 0
    m = (re.search(r"bounds=\((\d+),(\d+) (\d+)x(\d+)\)", region)
         or re.search(r"QRegion\((\d+),(\d+) (\d+)x(\d+)\)", region))
    return int(m[3]) * int(m[4])


def phase(stack):
    if "v3d_texture_subdata" in stack:
        return "texture upload (Mesa v3d_texture_subdata, CPU tiling)"
    if "QImage::detach" in stack:
        return "QImage::detach (full window image copy)"
    if "swapBuffers" in stack:
        return "swap (eglSwapBuffers)"
    if "_mesa_draw" in stack or "_mesa_Draw" in stack:
        return "draws (the textured quads)"
    return "other (frame begin/end, clears, state)"


def rates(runs):
    print("## Rates (summarize)\n")
    dirs = sorted(glob.glob(os.path.join(runs, "pi5-1win-r*")))
    ddb.main(["summarize"] + dirs)
    print()


def compose_rows(runs):
    print("## The compose row (attrib)\n")
    print("| Run | SVS /s | busy ms/s | compose ms/s | CPU ms/s | off CPU ms/s | ms a compose |")
    print("|---|---|---|---|---|---|---|")
    for d in sorted(glob.glob(os.path.join(runs, "pi5-attrib-1win-r*"))):
        buf = io.StringIO()
        out = os.path.join(d, "attrib.json")
        with redirect_stdout(buf):
            ddb.main(["attrib", d, "--json", out])
        a = json.load(open(out))[d]["probe1.jsonl"]["attrib"]
        k = a["keys"]["compose_swap:EFIS"]
        print("| %s | %.2f | %.1f | %.1f | %.1f | %.2f | %.2f |" % (
            os.path.basename(d), a["svs_fps"], a["busy_ms_per_s"], k["ms_per_s"],
            k["cpu_ms_per_s"], k["blocked_ms_per_s"], k["ms_per_call"]))
    print()


def profile(runs):
    print("## Where the compose's CPU goes (perf, GUI thread, 20 s at 1999 Hz)\n")
    total = comp = 0
    c = collections.Counter()
    for ln in open(os.path.join(runs, "pi5-perf-1win", "perf.folded")):
        stack, n = ln.rsplit(" ", 1)
        n = int(n)
        total += n
        if COMPOSE in stack:
            comp += n
            c[phase(stack)] += n
    print("On-CPU samples: %d; inside %s: %d (%.1f%%)\n" % (total, COMPOSE, comp, 100 * comp / total))
    print("| Phase | Samples | Share of the compose |")
    print("|---|---|---|")
    for k, v in c.most_common():
        print("| %s | %d | %.1f%% |" % (k, v, 100 * v / comp))
    print()


def regions(runs):
    print("## The region of every compose (qt.qpa.backingstore)\n")
    c = collections.Counter()
    for ln in open(os.path.join(runs, "pi5-region-1win", "journal1.txt")):
        if "Composing and flushing " not in ln:
            continue
        reg = ln.split("Composing and flushing ", 1)[1].split(" of QWidgetWindow")[0]
        a = bbox_px(reg)
        c[round(a / WINDOW_PX, 2)] += 1
    n = sum(c.values())
    print("Composes: %d\n" % n)
    print("| Bounding box, share of the window | Composes |")
    print("|---|---|")
    for k in sorted(c):
        print("| %.2f | %d |" % (k, c[k]))
    print()


def geometry(runs):
    print("## Painted widgets: rectangle in the window, paints/s (geom.py)\n")
    rows = json.load(open(os.path.join(runs, "pi5-geom-1win", "probe1.jsonl.geom.json")))
    print("| Class | Parent | x, y | w x h | paints/s |")
    print("|---|---|---|---|---|")
    for r in rows:
        if r["window"] != "DDB-MAIN" or r["class"] == "QWidget":
            continue
        x, y, w, h = r["rect"]
        print("| %s | %s | %d, %d | %dx%d | %.1f |" % (r["class"], r["parent"], x, y, w, h, r["paints_s"]))
    print()


def comptime(runs):
    print("## Compose time against the uploaded box (comptime.py, 60 s)\n")
    rows = [json.loads(ln) for ln in open(os.path.join(runs, "pi5-comptime-1win",
                                                       "probe1.jsonl.comptime.jsonl"))]
    g = collections.defaultdict(list)
    for r in rows:
        a = bbox_px(r["region"])
        g[None if a is None else round(a, -4)].append(r)
    print("| Box (Mpx) | Composes | wall ms median / mean | CPU ms median / mean |")
    print("|---|---|---|---|")
    xs, ys = [], []
    for a in sorted(g, key=lambda x: (x is None, x)):
        v = g[a]
        w = [x["ms"] for x in v]
        cpu = [x["cpu_ms"] for x in v]
        print("| %s | %d | %.2f / %.2f | %.2f / %.2f |" % (
            "?" if a is None else "%.2f" % (a / 1e6), len(v), S.median(w), S.mean(w),
            S.median(cpu), S.mean(cpu)))
        if a is not None:
            xs += [a / 1e6] * len(v)
            ys += cpu
    slope, icpt = S.linear_regression(xs, ys)
    print("\nCPU ms a compose = %.2f + %.2f x box Mpx (least squares, %d composes)\n" % (icpt, slope, len(xs)))


def main():
    runs = sys.argv[1]
    rates(runs)
    compose_rows(runs)
    profile(runs)
    regions(runs)
    geometry(runs)
    comptime(runs)


if __name__ == "__main__":
    main()
