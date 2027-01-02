#!/usr/bin/env python3
"""QUICK2 (AER-9674, pyEfis#1181): tables.md from the run directories.

    python3 make_tables.py <runs dir> [<runs dir> ...] > tables.md

FRAME1's tables (docs/perf/frame1/make_tables.py), plus what QUICK2 compares:
the main window with its HSI drawn each way, the HSI's own updates, the
GUI-thread time the HSI costs under each way (from the attribution runs), and
each run's temperature, throttling and whole-system CPU.
"""
import collections
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# QUICK1's builder, under its own name: it imports FRAME1's as make_tables.
_spec = importlib.util.spec_from_file_location(
    "quick1_make_tables", os.path.join(HERE, "..", "quick1", "make_tables.py"))
q1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(q1)
f1 = q1.f1
ddb = q1.ddb

_group_of = f1.group_of


def group_of(key):
    if key.startswith("quick2:view "):
        return "Qt Quick view: read the controller, set changed properties, " + key.split(" ", 1)[1], "ours"
    if "QQuickWidget" in key:
        return "QQuickWidget: " + key, "Qt"
    if key == "event:UpdateRequest":
        # A QWidget window's UpdateRequest is keyed flush:<window>; the only
        # other window here is the container's QQuickView.
        return "container's QQuickView: polish and sync (GUI thread waits on the render thread)", "Qt"
    return _group_of(key)


f1.group_of = group_of

ORDER = ("w", "qw", "qwt", "con", "hide")
NAMES = {"w": "today: the HSI a widget",
         "qw": "QQuickWidget",
         "qwt": "QQuickWidget, WA_AlwaysStackOnTop",
         "con": "window container (QQuickView, render thread)",
         "hide": "control: HSI hidden, nothing drawn"}

#: Attribution keys that are the HSI's own, under any way.
def hsi_key(k):
    return (k in ("paint:HSI", "event:UpdateRequest", "event:UpdateLater")
            or k.startswith("quick2:") or "QQuickWidget" in k or "QWindowContainer" in k)


def kind(cfg):
    m = re.search(r"-(w|qw|qwt|con|hide)$", cfg)
    return m.group(1) if m else cfg


def main_quick(recs):
    rates = [r for r in ddb.steady_records(recs) if r.get("main_quick")]
    tot = sum(r["s"] for r in rates)
    if not tot:
        return {}
    out = {}
    for k in ("syncs_per_s", "changes_per_s", "frames_per_s"):
        out[k] = sum(r["main_quick"]["HSI"][k] * r["s"] for r in rates) / tot
    return out


def compare_table(runs, bench):
    groups = collections.OrderedDict((k, []) for k in ORDER)
    for r in runs:
        c = r["config"]
        if r["meta"].get("bench") == bench and "attrib" not in c and "cap-" not in c:
            groups.setdefault(kind(c), []).append(r)
    out = ["| Main window's HSI | Runs | SVS /s | HSI updates /s | Slowest main air data /s | "
           "Main window flushes /s | GUI busy | GUI CPU % | GPU render % | Display server GPU % | "
           "Process CPU % | Temp C | Throttled samples | System CPU % |", "|" + "---|" * 14]
    for k, rs in groups.items():
        if not rs:
            continue
        sums = [ddb.summarize_run(r["recs"]) for r in rs]
        hsi = []
        for s, r in zip(sums, rs):
            hsi.append(s["windows"].get("EFIS", {}).get("paints_per_s", {}).get("HSI"))
        sam = [q1.samples(r["dir"]) for r in rs]
        out.append("| %s | %d | %s | %s | %s (%s) | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            NAMES.get(k, k), len(rs), q1.rng([s["svs_fps"] for s in sums]),
            q1.rng(hsi) if k != "hide" else "-",
            q1.rng([s["main_air"] for s in sums]), sums[0].get("main_air_slowest") or "-",
            q1.rng([s["windows"].get("EFIS", {}).get("fps") for s in sums]),
            q1.rng([s["gui_busy"] for s in sums], "%.2f"), q1.rng([s["gui_cpu"] for s in sums], "%.0f"),
            q1.rng([s["gpu_render"] for s in sums], "%.0f"),
            q1.rng([q1.mean_key(x, "server_gpu") for x in sam], "%.0f"),
            q1.rng([s["proc_cpu"] for s in sums], "%.0f"),
            q1.rng([q1.mean_key(x, "temp_c") for x in sam]),
            q1.rng([100.0 * sum(1 for y in x if y.get("throttled")) / len(x) if x else None for x in sam],
                   "%.0f%%"),
            q1.rng([q1.mean_key(x, "system_cpu") for x in sam], "%.0f")))
    return "\n".join(out)


def cost_table(runs):
    """GUI-thread time per attribution run: the whole busy time, per SVS
    frame, and the keys that are the HSI's own under each way."""
    out = ["| Bench | Main window's HSI | GUI busy ms/s | SVS /s | busy ms per SVS frame | HSI's own keys ms/s "
           "| of it | HSI updates /s | ms per HSI update |", "|" + "---|" * 9]
    for r in runs:
        if "attrib" not in r["config"]:
            continue
        k = kind(r["config"])
        a = ddb.summarize_attrib(r["recs"])
        keys = a["keys"] if a else {}
        s = ddb.summarize_run(r["recs"])
        busy = (s["gui_busy"] or 0) * 1000.0
        parts = {g: v.get("ms_per_s", 0.0) for g, v in keys.items() if hsi_key(g)}
        ms = sum(parts.values())
        upd = s["windows"].get("EFIS", {}).get("paints_per_s", {}).get("HSI")
        detail = ", ".join("%s %.1f" % (g, v) for g, v in sorted(parts.items(), key=lambda kv: -kv[1])
                           if v >= 0.1) or "-"
        out.append("| %s | %s | %.0f | %.1f | %.1f | %.1f | %s | %s | %s |" % (
            r["meta"].get("bench"), NAMES.get(k, k), busy, s["svs_fps"] or 0,
            busy / s["svs_fps"] if s["svs_fps"] else 0, ms, detail,
            "%.1f" % upd if upd else "-", "%.2f" % (ms / upd) if upd else "-"))
    return "\n".join(out)


def main(dirs):
    runs = [r for r in f1.load_runs(dirs)]
    print("# QUICK2 tables\n\nBuilt by `make_tables.py` from the run directories in `raw-*.tgz`. "
          "Repeats as min-max.\n")
    for bench in ("pi5", "beelink"):
        if not any(r["meta"].get("bench") == bench for r in runs):
            continue
        print("## %s: the main window, the HSI drawn each way\n" % bench)
        print(compare_table(runs, bench))
        print()
    print("## GUI-thread time (attribution runs)\n")
    print("The HSI's own keys: its widget paint, or the view pass and the Qt Quick surface's events "
          "(a QQuickWidget's render, a container's polish and sync).\n")
    print(cost_table(runs))
    print()
    mq = [(r["name"], main_quick(r["recs"])) for r in runs if kind(r["config"]) in ("qw", "qwt", "con")]
    if mq:
        print("## The views' own counts\n")
        print("Syncs: view passes (after each FIX drain and on flag wakes). Changes: passes that set a "
              "property. Frames: the container's QQuickView frames presented.\n")
        print("| Run | Syncs /s | Changes /s | Container frames /s |\n|---|---|---|---|")
        for name, q in mq:
            if q:
                print("| %s | %.1f | %.1f | %.1f |" % (name, q["syncs_per_s"], q["changes_per_s"],
                                                      q["frames_per_s"]))
        print()
    print("## FRAME1's frame-rate table, every run\n")
    print(f1.rates_table([r for r in runs if "cap-" not in r["config"]]))
    groups = collections.OrderedDict()
    for r in runs:
        if "-attrib-" in r["config"] + "-":
            groups.setdefault(r["config"], []).append(r)
    for cfg, rs in groups.items():
        a = f1.attrib_rows(rs)
        if not a:
            continue
        print("\n## %s: GUI-thread time by cost\n" % cfg)
        print(f1.attrib_table(a))


if __name__ == "__main__":
    main(sys.argv[1:])
