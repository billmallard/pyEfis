#!/usr/bin/env python3
"""QUICK1 (AER-9542, pyEfis#1180): tables.md from the run directories.

    python3 make_tables.py <runs dir> [<runs dir> ...] > tables.md

FRAME1's tables (docs/perf/frame1/make_tables.py, the same summarize and
attribution functions), plus what QUICK1 compares: the second window's two
moved instruments by name in every configuration, the V3D's render engine,
the Qt Quick window's own counts, and each run's temperature, throttling and
whole-system CPU (a hot or shared bench moves every rate).
"""
import collections
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "frame1"))
import make_tables as f1  # noqa: E402
ddb = f1.ddb

_group_of = f1.group_of


def group_of(key):
    """FRAME1's rows, and the Qt Quick window's own."""
    if key == "quick:frame":
        return "Qt Quick window: frame start (afterAnimating: FIX drain, then the views)", "ours"
    if key.startswith("quick:view "):
        return "Qt Quick view: read the controller, set changed properties, " + key.split(" ", 1)[1], "ours"
    if key == "event:UpdateRequest":
        # A QWidget window's UpdateRequest is keyed flush:<window>; the only
        # other top-level window in these runs is the QQuickView.
        return "Qt Quick window: polish and sync (GUI thread waits on the render thread)", "Qt"
    return _group_of(key)


f1.group_of = group_of

MOVED = ("HSI", "Airspeed")
ORDER = ("six", "twow", "twoq", "twoqa", "twoqf")
NAMES = {"six": "today: six-pack, widgets", "twow": "control: HSI + airspeed dial, widgets",
         "twoq": "QUICK1: HSI + airspeed dial, Qt Quick (drain in the polish pass)",
         "twoqa": "QUICK1: HSI + airspeed dial, Qt Quick (drain on afterAnimating)",
         "twoqf": "QUICK1: HSI + airspeed dial, Qt Quick (drain on a FrameAnimation tick)"}


def kind(cfg):
    m = re.search(r"(six|twow|twoqa|twoqf|twoq)$", cfg)
    return m.group(1) if m else cfg


def samples(d):
    """The sampler's records inside the measured window."""
    p = os.path.join(d, "sample.jsonl")
    if not os.path.exists(p):
        return []
    out = []
    for line in open(p):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("live", True):
            out.append(r)
    return out


def mean_key(recs, key):
    v = [r[key] for r in recs if isinstance(r.get(key), (int, float))]
    return statistics.mean(v) if v else None


def rng(vals, fmt="%.1f"):
    vals = [v for v in vals if v is not None]
    if not vals:
        return "-"
    lo, hi = min(vals), max(vals)
    return fmt % lo if fmt % lo == fmt % hi else (fmt % lo) + "-" + (fmt % hi)


def second_rates(s):
    """{class: updates/s} for the moved instruments in the second window."""
    w = s["windows"].get("SECOND", {})
    p = dict(w.get("paints_per_s", {}))
    return {c: p.get(c) for c in MOVED}


def quick_rates(recs):
    rates = [r for r in ddb.steady_records(recs) if r.get("quick")]
    tot = sum(r["s"] for r in rates)
    if not tot:
        return {}
    return {k: sum(r["quick"][k] * r["s"] for r in rates) / tot
            for k in ("swaps_per_s", "fresh_frames_per_s", "wakes_per_s", "started_per_s")
            if all(k in r["quick"] for r in rates)}


def compare_table(runs, bench):
    groups = collections.OrderedDict((k, []) for k in ORDER)
    for r in runs:
        if r["meta"].get("bench") == bench and "attrib" not in r["config"]:
            groups.setdefault(kind(r["config"]), []).append(r)
    out = ["| Second window | Runs | SVS /s | 2nd window frames /s | HSI /s | Airspeed /s | "
           "Slowest of the 2nd window /s | GUI busy | GUI CPU % | V3D/GPU render % | Process CPU % | "
           "Temp C | Throttled samples | System CPU % |", "|" + "---|" * 14]
    for k, rs in groups.items():
        if not rs:
            continue
        sums = [ddb.summarize_run(r["recs"], r["meta"].get("second_content")) for r in rs]
        sec = [second_rates(s) for s in sums]
        frames = []
        for s, r in zip(sums, rs):
            if k.startswith("twoq"):
                frames.append(quick_rates(r["recs"]).get("fresh_frames_per_s"))
            else:
                frames.append(s["windows"].get("SECOND", {}).get("fps"))
        sam = [samples(r["dir"]) for r in rs]
        out.append("| %s | %d | %s | %s | %s | %s | %s (%s) | %s | %s | %s | %s | %s | %s | %s |" % (
            NAMES.get(k, k), len(rs), rng([s["svs_fps"] for s in sums]), rng(frames),
            rng([x["HSI"] for x in sec]), rng([x["Airspeed"] for x in sec]),
            rng([s["second_metric"] for s in sums]), sums[0].get("second_slowest") or "-",
            rng([s["gui_busy"] for s in sums], "%.2f"), rng([s["gui_cpu"] for s in sums], "%.0f"),
            rng([s["gpu_render"] for s in sums], "%.0f"), rng([s["proc_cpu"] for s in sums], "%.0f"),
            rng([mean_key(x, "temp_c") for x in sam]),
            rng([100.0 * sum(1 for y in x if y.get("throttled")) / len(x) if x else None for x in sam], "%.0f%%"),
            rng([mean_key(x, "system_cpu") for x in sam], "%.0f")))
    return "\n".join(out)


def second_cost_table(runs):
    """The second window's own GUI-thread time, from the attribution runs.
    A widget window: every flush of the window (its UpdateRequest, paints
    nested inside, inclusive wall). The Qt Quick window: its frame start, its
    view passes and its polish/sync wait (exclusive; the FIX drain inside the
    frame start is its own row, as the drain the widget runs get from the
    attitude indicator's clock is)."""
    out = ["| Bench | Second window | ms/s | of it | per instrument update (ms) |", "|---|---|---|---|---|"]
    for r in runs:
        if "attrib" not in r["config"]:
            continue
        k = kind(r["config"])
        rates = ddb.steady_records(r["recs"])
        tot = sum(x["s"] for x in rates) or 1.0
        if k.startswith("twoq"):
            a = ddb.summarize_attrib(r["recs"])["keys"]
            parts = {g: a.get(g, {}).get("ms_per_s", 0.0) for g in a
                     if g.startswith("quick:") or g == "event:UpdateRequest"}
            ms = sum(parts.values())
            detail = ", ".join("%s %.1f" % (g.replace("event:UpdateRequest", "polish/sync"), v)
                               for g, v in sorted(parts.items(), key=lambda kv: -kv[1]))
        else:
            ms = sum((x["windows"].get("SECOND", {}).get("fps") or 0) *
                     (x["windows"].get("SECOND", {}).get("frame_ms") or 0) * x["s"] for x in rates) / tot
            detail = "flushes incl. paints"
        s = ddb.summarize_run(r["recs"], r["meta"].get("second_content"))
        upd = s["second_metric"]
        out.append("| %s | %s | %.1f | %s | %s |" % (r["meta"].get("bench"), NAMES.get(k, k), ms, detail,
                                                    "%.2f" % (ms / upd) if upd else "-"))
    return "\n".join(out)


def main(dirs):
    runs = f1.load_runs(dirs)
    print("# QUICK1 tables\n\nBuilt by `make_tables.py` from the run directories in `raw-*.tgz`. "
          "Repeats as min-max.\n")
    for bench in ("pi5", "beelink"):
        if not any(r["meta"].get("bench") == bench for r in runs):
            continue
        print("## %s: the three second windows\n" % bench)
        print(compare_table(runs, bench))
        print()
    print("## The second window's GUI-thread cost (attribution runs)\n")
    print(second_cost_table(runs))
    print()
    print("## FRAME1's frame-rate table, every run\n")
    print(f1.rates_table(runs))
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
        print("\n### %s: widgets and views\n" % cfg)
        print(f1.widget_table(a))
    qs = [(r["name"], quick_rates(r["recs"])) for r in runs if kind(r["config"]).startswith("twoq")]
    if qs:
        print("\n## The Qt Quick window's own counts\n")
        print("Swaps: every frame the render thread presented. Fresh: frames that carried a changed "
              "property. Wakes: frame requests posted by the first FIX arrival after a frame.\n")
        print("Started: frames whose start ran the drain (the view pass). Swaps: every frame the render "
              "thread presented.\n")
        print("| Run | Started /s | Swaps /s | Fresh frames /s | Wakes /s |\n|---|---|---|---|---|")
        for name, q in qs:
            print("| %s | %s | %s | %s | %s |" % (name, rng([q.get("started_per_s")], "%.2f"),
                                                  rng([q.get("swaps_per_s")], "%.2f"),
                                                  rng([q.get("fresh_frames_per_s")], "%.2f"),
                                                  rng([q.get("wakes_per_s")], "%.2f")))


if __name__ == "__main__":
    main(sys.argv[1:])
