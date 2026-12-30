#!/usr/bin/env python3
"""GLPASS1 (AER-9469, pyEfis#1141): analysis.md from pi.sh / bl.sh run dirs.

    python3 analyze.py <runs dir> > analysis.md

Run labels are <kind>-<variant>[-rN] with kind 1win (rates), attrib (FRAME1
attribution), comptime (COMPOSE1's compose timer) or grab, and variant dev (no
patch), gl, img (glpass.py's two modes) or off (the patch loaded, nothing
changed). Frame rates and attribution come from FRAME1's own functions
(docs/perf/frame1/make_tables.py, tools/dual_display_bench.py).
"""
import collections
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "frame1"))
import make_tables as mt  # noqa: E402
ddb = mt.ddb

VARIANTS = ("dev", "gl", "img", "off")
# The widgets glpass.py takes over on the PFD (the tapes, HSI and readouts
# over the AI), and the parent Screen, which Qt repaints under them.
GAUGES = ("Altimeter_Tape", "Airspeed_Tape", "Alt_Trend_Tape", "HSI", "DescribedInstrument",
          "NumericalDisplay", "NumericalScrollDisplay", "AltSelBox")


def variant(name):
    m = re.search(r"-(dev|gl|img|off)(?:-r\d+)?$", name)
    return m.group(1) if m else None


def kind(name):
    m = re.match(r"(?:pi5|beelink)-(1win|attrib|comptime|grab)-", name)
    return m.group(1) if m else None


def mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def f(v, n=1):
    return "-" if v is None else "%.*f" % (n, v)


def rates(runs):
    """SVS/s and GUI-thread figures of the plain runs, per variant."""
    out = {}
    for v in VARIANTS:
        rs = [r for r in runs if kind(r["name"]) == "1win" and variant(r["name"]) == v]
        if not rs:
            continue
        s = [ddb.summarize_run(r["recs"], None) for r in rs]
        out[v] = {"n": len(rs), "svs": [x["svs_fps"] for x in s], "busy": [x["gui_busy"] for x in s],
                  "cpu": [x["gui_cpu"] for x in s], "air": [x["main_air"] for x in s],
                  "names": [r["name"] for r in rs]}
    return out


def attrib(runs):
    """Mean attribution per variant, with the rows this record compares."""
    out = {}
    for v in VARIANTS:
        rs = [r for r in runs if kind(r["name"]) == "attrib" and variant(r["name"]) == v]
        a = mt.attrib_rows(rs) if rs else None
        if not a:
            continue
        row = lambda g: mean(a["rows"][g]["ms"]) if g in a["rows"] else 0.0
        rowc = lambda g: mean(a["rows"][g]["cpu"]) if g in a["rows"] else 0.0
        n = lambda g: mean(a["rows"][g]["n"]) if g in a["rows"] else 0.0
        comp = [g for g in a["rows"] if g.startswith("GL compose + swap")]
        flush = [g for g in a["rows"] if g.startswith("window flush")]
        gauges = sum(row("paint: " + c) for c in GAUGES)
        out[v] = {"a": a, "fps": a["head"]["svs_fps"], "busy": a["head"]["busy_ms_per_s"],
                  "cpu": a["head"]["gui_cpu_ms_per_s"],
                  "compose": sum(row(g) for g in comp), "compose_n": sum(n(g) for g in comp),
                  "compose_cpu": sum(rowc(g) for g in comp),
                  "flush": sum(row(g) for g in flush), "flush_blk": sum(mean(a["rows"][g]["blk"]) for g in flush),
                  "gauges": gauges, "screen": row("paint: Screen"), "ai": row("paint: AI"),
                  "svs_draw": row("SVS GL draw (paint_frame)"), "map": row("paint: MovingMap"),
                  "per_gauge": {c: (row("paint: " + c), n("paint: " + c)) for c in GAUGES},
                  "names": [r["name"] for r in rs]}
    return out


def comptime(top):
    """COMPOSE1's per-compose rows: the uploaded box against the AI's rect."""
    out = {}
    for d in sorted(glob.glob(os.path.join(top, "*comptime-*"))):
        v = variant(os.path.basename(d))
        rows = []
        for p in glob.glob(os.path.join(d, "probe1.jsonl.comptime.jsonl")):
            rows = [json.loads(x) for x in open(p) if x.strip()]
        if not rows:
            continue
        hist = collections.Counter()
        cpu = collections.defaultdict(list)
        for r in rows:
            reg = r.get("region") or "QRegion(null)"
            m = re.search(r"bounds=\((\d+),(\d+) (\d+)x(\d+)\)", reg) or re.search(r"QRegion\((\d+),(\d+) (\d+)x(\d+)\)", reg)
            if m:
                w, h = int(m.group(3)), int(m.group(4))
                box = "%dx%d" % (w, h)
                mpx = w * h / 1e6
            else:
                box, mpx = "none", 0.0
            k = "none (no upload)" if mpx == 0 else ("AI rect only" if box == "1248x1200" else
                                                       "AI rect + right column" if mpx > 1.5 else "other (%s)" % box)
            hist[k] += 1
            cpu[k].append(r["cpu_ms"])
        out[v] = {"n": len(rows), "hist": hist, "cpu": {k: mean(x) for k, x in cpu.items()},
                  "cpu_all": mean([r["cpu_ms"] for r in rows]), "wall_all": mean([r["ms"] for r in rows])}
    return out


def glpass_counts(top):
    out = {}
    for p in sorted(glob.glob(os.path.join(top, "*", "probe1.jsonl.glpass.json"))):
        name = os.path.basename(os.path.dirname(p))
        out[name] = json.load(open(p))
    return out


def main(top):
    runs = mt.load_runs([top])
    rt, at, ct, gc = rates(runs), attrib(runs), comptime(top), glpass_counts(top)
    print("# GLPASS1 analysis\n\nBuilt by `analyze.py` from `%s`.\n" % os.path.basename(top.rstrip("/")))
    print("## The comparison\n")
    print("SVS/s and GUI busy from the plain runs (each repeat listed). Every ms/s from the attributed runs "
          "(mean of the repeats). \"Gauges\" is the paint rows of %s; in gl and img they run inside the AI's "
          "paint, which is charged only its own exclusive time.\n" % ", ".join(GAUGES))
    print("| Row | " + " | ".join(v for v in VARIANTS if v in rt or v in at) + " |")
    vs = [v for v in VARIANTS if v in rt or v in at]
    print("|---|" + "---|" * len(vs))
    def line(label, fn):
        print("| %s | %s |" % (label, " | ".join(fn(v) for v in vs)))
    line("SVS /s, plain runs", lambda v: ", ".join(f(x) for x in rt[v]["svs"]) if v in rt else "-")
    line("GUI busy, plain runs", lambda v: ", ".join(f(x, 2) for x in rt[v]["busy"]) if v in rt else "-")
    line("GUI CPU %, plain runs", lambda v: ", ".join(f(x, 0) for x in rt[v]["cpu"]) if v in rt else "-")
    line("SVS /s, attributed runs", lambda v: f(at[v]["fps"]) if v in at else "-")
    line("Compose + swap ms/s", lambda v: f(at[v]["compose"]) if v in at else "-")
    line("Compose + swap CPU ms/s", lambda v: f(at[v]["compose_cpu"]) if v in at else "-")
    line("Composes /s", lambda v: f(at[v]["compose_n"]) if v in at else "-")
    line("ms a compose", lambda v: f(at[v]["compose"] / at[v]["compose_n"], 2) if v in at and at[v]["compose_n"] else "-")
    line("Window flush outside paint and compose ms/s", lambda v: f(at[v]["flush"]) if v in at else "-")
    line("Gauges' paints ms/s", lambda v: f(at[v]["gauges"]) if v in at else "-")
    line("Screen (parent) paint ms/s", lambda v: f(at[v]["screen"]) if v in at else "-")
    line("AI paint ms/s (exclusive; holds the gl/img draw calls)", lambda v: f(at[v]["ai"]) if v in at else "-")
    line("SVS GL draw ms/s", lambda v: f(at[v]["svs_draw"]) if v in at else "-")
    line("Moving map paint ms/s", lambda v: f(at[v]["map"]) if v in at else "-")
    line("**Compose + gauges + Screen + AI ms/s**", lambda v: f(at[v]["compose"] + at[v]["gauges"] + at[v]["screen"] + at[v]["ai"]) if v in at else "-")
    line("Busy ms/s (attributed)", lambda v: f(at[v]["busy"], 0) if v in at else "-")
    line("GUI CPU ms/s (attributed)", lambda v: f(at[v]["cpu"], 0) if v in at else "-")
    line("**Busy ms per SVS frame**", lambda v: f(at[v]["busy"] / at[v]["fps"], 1) if v in at and at[v]["fps"] else "-")
    print("\n## The gauges, per class (attributed runs: ms/s, paints/s)\n")
    print("| Class | " + " | ".join(vs) + " |")
    print("|---|" + "---|" * len(vs))
    for c in GAUGES:
        print("| %s | %s |" % (c, " | ".join(
            ("%.1f ms/s, %.1f/s" % at[v]["per_gauge"][c]) if v in at else "-" for v in vs)))
    if ct:
        print("\n## Every compose's uploaded box (comptime runs, 60 s)\n")
        keys = sorted({k for v in ct.values() for k in v["hist"]})
        print("| Box | " + " | ".join("%s: composes, CPU ms each" % v for v in ct) + " |")
        print("|---|" + "---|" * len(ct))
        for k in keys:
            print("| %s | %s |" % (k, " | ".join("%d, %s" % (ct[v]["hist"].get(k, 0), f(ct[v]["cpu"].get(k), 2))
                                                   for v in ct)))
        print("| all | %s |" % " | ".join("%d, %s (wall %s)" % (ct[v]["n"], f(ct[v]["cpu_all"], 2), f(ct[v]["wall_all"], 2))
                                          for v in ct))
    if gc:
        print("\n## glpass.py's own counters (whole run, warm-up included)\n")
        print("| Run | Gauges taken over | AI paints | GL-pass draws | Gauge renders | Image redraws / reuses "
              "| Forwarded updates | Raster paints swallowed |")
        print("|---|---|---|---|---|---|---|---|")
        for name, d in gc.items():
            print("| %s | %s | %d | %d | %d | %d / %d | %d | %d |" % (
                name, ", ".join(g["class"] for g in d["gauges"]) or "-", d["ai_paints"], d["gl_paints"],
                d["renders"], d["img_redraws"], d["img_reuses"], d["forwards"], d["raster_paints_after"]))
    print("\n## FRAME1's full tables\n")
    plain = [r for r in runs if kind(r["name"]) == "1win"]
    print(mt.rates_table(plain + [r for r in runs if kind(r["name"]) == "attrib"]))
    for v in vs:
        if v in at:
            print("\n### attrib-%s: GUI-thread time by cost\n" % v)
            print(mt.attrib_table(at[v]["a"]))
            print("\n### attrib-%s: widgets\n" % v)
            print(mt.widget_table(at[v]["a"]))


if __name__ == "__main__":
    main(sys.argv[1])
