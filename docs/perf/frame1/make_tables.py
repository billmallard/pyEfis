#!/usr/bin/env python3
"""FRAME1 (AER-9297, pyEfis#1077): tables.md from the run directories.

    python3 make_tables.py <runs dir> [<runs dir> ...] > tables.md

Reads every run directory with tools/dual_display_bench.py's own summarize,
attrib and driver functions. Plain runs give the frame rates; DDB_ATTRIB runs
(label ``attrib-*``) give the per-key attribution; ``drv-*`` and ``gdb-*`` runs
give the driver messages. Repeats are shown min-max; attribution rows are the
mean of the repeats, ranked by it.
"""
import collections
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "tools"))
import dual_display_bench as ddb  # noqa: E402

FLOOR_FPS = 15.0


def group_of(key):
    """The README row a key belongs to, and who owns it."""
    if key.startswith("paint:"):
        cls = key[len("paint:"):].replace("/frame", "")
        return "paint: " + cls, "ours"
    if key == "svs_draw":
        return "SVS GL draw (paint_frame)", "ours"
    if key == "fix_drain":
        return "FIX value updates (FIXCOAL1 drain, slots run inside)", "ours"
    if key == "ai_frame_step":
        return "AI frame step (pose sample, SVS camera)", "ours"
    if key.startswith("metacall:"):
        return "queued calls (signals across threads)", "ours"
    if key.startswith("timer:"):
        return "timers", "ours"
    if key.startswith("compose_swap:"):
        return "GL compose + swap, window " + key.split(":", 1)[1], "Qt + driver"
    if key.startswith("flush:"):
        return "window flush outside paint and swap, window " + key.split(":", 1)[1], "Qt"
    if key == "probe":
        return "probe's own timers", "probe"
    return "other Qt events", "Qt"


def load_runs(dirs):
    runs = []
    for top in dirs:
        for d in sorted(glob.glob(os.path.join(top, "*"))):
            if not os.path.exists(os.path.join(d, "meta.json")):
                continue
            meta = json.load(open(os.path.join(d, "meta.json")))
            probes = sorted(glob.glob(os.path.join(d, "probe*.jsonl")))
            if not probes:
                continue
            recs = ddb.load_jsonl(probes[0])
            runs.append({"dir": d, "name": os.path.basename(d), "config": meta["config"],
                         "meta": meta, "recs": recs})
    return runs


def fmt_range(vals, n=1):
    vals = [v for v in vals if v is not None]
    if not vals:
        return "-"
    lo, hi = min(vals), max(vals)
    return ("%.*f" % (n, lo)) if abs(hi - lo) < 10 ** -n else "%.*f-%.*f" % (n, lo, n, hi)


def rates_table(runs):
    groups = collections.OrderedDict()
    for r in runs:
        groups.setdefault(r["config"], []).append(r)
    out = ["| Config | Runs | SVS /s | Main air data /s (slowest) | 2nd display /s (slowest) | Gap p95 ms "
           "| GUI busy | GUI CPU % | Main frame ms (paint / swap / other) |", "|" + "---|" * 9]
    for cfg, rs in groups.items():
        sums = [ddb.summarize_run(r["recs"], r["meta"].get("second_content")) for r in rs]
        mw = lambda k: fmt_range([s["windows"].get("EFIS", {}).get(k) for s in sums])
        out.append("| %s | %d | %s | %s (%s) | %s | %s | %s | %s | %s (%s / %s / %s) |" % (
            cfg, len(rs), fmt_range([s["svs_fps"] for s in sums]),
            fmt_range([s["main_air"] for s in sums]), sums[0].get("main_air_slowest") or "-",
            (fmt_range([s["second_metric"] for s in sums]) + " (%s)" % sums[0]["second_slowest"])
            if sums[0].get("second_slowest") else "-",
            fmt_range([s["gap_p95_ms"] for s in sums], 0), fmt_range([s["gui_busy"] for s in sums], 2),
            fmt_range([s["gui_cpu"] for s in sums], 0), mw("frame_ms"), mw("paint_ms"),
            mw("compose_swap_ms"), mw("flush_other_ms")))
    return "\n".join(out)


def attrib_rows(rs):
    """Rows (grouped keys), mean over the repeats, with min-max kept."""
    per = [ddb.summarize_attrib(r["recs"]) for r in rs]
    per = [p for p in per if p]
    if not per:
        return None
    rows = collections.defaultdict(lambda: {"ms": [], "cpu": [], "blk": [], "n": []})
    owners = {}
    for p in per:
        acc = collections.defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
        for k, v in p["keys"].items():
            g, o = group_of(k)
            owners[g] = o
            a = acc[g]
            a[0] += v["ms_per_s"]
            a[1] += v["cpu_ms_per_s"]
            a[2] += v["blocked_ms_per_s"]
            # A view's frame paint is the same repaint as its viewport's.
            if not k.endswith("/frame"):
                a[3] += v["per_s"]
        for g in owners:
            a = acc.get(g, [0.0, 0.0, 0.0, 0.0])
            rows[g]["ms"].append(a[0])
            rows[g]["cpu"].append(a[1])
            rows[g]["blk"].append(a[2])
            rows[g]["n"].append(a[3])
    mean = lambda v: sum(v) / len(v) if v else 0.0
    head = {k: mean([p[k] for p in per]) for k in
            ("busy_ms_per_s", "keys_ms_per_s", "unexplained_busy_ms_per_s", "gui_cpu_ms_per_s",
             "cpu_outside_events_ms_per_s", "idle_ms_per_s", "svs_fps", "drains_per_s")}
    nodata = collections.defaultdict(list)
    for p in per:
        for k, v in p["nodata_paints_per_s"].items():
            if not k.endswith("/frame"):
                nodata[k].append(v)
    return {"rows": rows, "owners": owners, "head": head, "nodata": nodata, "n": len(per),
            "unnested": [p["unnested_per_s"] for p in per]}


def attrib_table(a):
    h = a["head"]
    busy = h["busy_ms_per_s"]
    fps = h["svs_fps"]
    out = ["Busy %.0f ms/s, SVS %.2f frames/s, so %.1f ms of GUI-thread time per SVS frame. "
           "Keys sum to %.1f ms/s; unexplained %.1f ms/s. GUI CPU %.0f ms/s, of it %.1f ms/s outside "
           "any event. Idle %.0f ms/s. FIX drains %.1f/s. Mean of %d repeat(s)." % (
               busy, fps, busy / fps if fps else 0, h["keys_ms_per_s"], h["unexplained_busy_ms_per_s"],
               h["gui_cpu_ms_per_s"], h["cpu_outside_events_ms_per_s"], h["idle_ms_per_s"],
               h["drains_per_s"], a["n"]), "",
           "| Rank | Cost | ms/s (repeats) | Share of busy | ms per SVS frame | CPU ms/s | Blocked ms/s "
           "| Calls/s | ms/call | Owner |", "|" + "---|" * 10]
    mean = lambda v: sum(v) / len(v) if v else 0.0
    ranked = sorted(a["rows"].items(), key=lambda kv: -mean(kv[1]["ms"]))
    for i, (g, v) in enumerate(ranked, 1):
        ms = mean(v["ms"])
        if ms < 0.5:
            continue
        n = mean(v["n"])
        out.append("| %d | %s | %.1f (%s) | %.1f%% | %.2f | %.1f | %.1f | %.1f | %s | %s |" % (
            i, g, ms, fmt_range(v["ms"]), 100.0 * ms / busy if busy else 0, ms / fps if fps else 0,
            mean(v["cpu"]), mean(v["blk"]), n, ("%.2f" % (ms / n)) if n else "-", a["owners"][g]))
    return "\n".join(out)


def widget_table(a):
    mean = lambda v: sum(v) / len(v) if v else 0.0
    out = ["| Widget class | Paints/s | ms/paint | Paints/s with no FIX drain since its last paint "
           "| Share of its paints | FIX drains/s |", "|" + "---|" * 6]
    drains = a["head"]["drains_per_s"]
    rows = [(g[len("paint: "):], v) for g, v in a["rows"].items() if g.startswith("paint: ")]
    for cls, v in sorted(rows, key=lambda kv: -mean(kv[1]["ms"])):
        n = mean(v["n"])
        if n < 0.5:
            continue
        nd = mean(a["nodata"].get(cls, []))
        out.append("| %s | %.1f | %.2f | %.1f | %.0f%% | %.1f |" % (
            cls, n, mean(v["ms"]) / n, nd, 100.0 * nd / n if n else 0, drains))
    return "\n".join(out)


def driver_table(rs):
    out = []
    for r in rs:
        d = ddb.summarize_driver(r["recs"])
        jr = os.path.join(r["dir"], "journal1.txt")
        journal = sum(1 for line in open(jr, errors="replace") if line.startswith("Blocking on")) \
            if os.path.exists(jr) else None
        out.append("**%s**: %d driver messages logged by the probe (%d in the measured window); "
                   "%s `Blocking on` lines in the journal. By kind: %s" % (
                       r["name"], d["messages"], d["measured_window"], journal,
                       ", ".join("%s %d" % kv for kv in sorted(d["by_kind"].items())) or "none"))
        if d["by_site"]:
            out += ["", "| Kind | Open key (innermost) | Innermost Python frame | Count |", "|---|---|---|---|"]
            for k, key, py, c in d["by_site"]:
                out.append("| %s | %s | %s | %d |" % (k, key, py, c))
        out.append("")
    return "\n".join(out)


def _named_frames(bt):
    return [n for _, n in re.findall(r"^#(\d+)\s+(?:0x[0-9a-f]+ in )?([A-Za-z_][^\s(]*)", bt, flags=re.M)]


def gdb_table(rs):
    """Native frames of each block from gdbstack.sh: the innermost three Qt
    functions above the driver, and the widget-side path that reached them."""
    out = []
    for r in rs:
        p = os.path.join(r["dir"], "gdb.txt")
        if not os.path.exists(p):
            continue
        txt = open(p, errors="replace").read()
        blocks = re.split(r"^=== block \d+: ", txt, flags=re.M)[1:]
        sites = collections.Counter()
        for b in blocks:
            head, _, bt = b.partition("\n")
            q = [n for n in _named_frames(bt) if n.startswith("Q")]
            via = "a QGraphicsView viewport's paintEvent" if "sendThroughObjectEventFilters" in bt else \
                "QGraphicsTextItem::paint" if "QGraphicsTextItem::paint" in bt else "other"
            sites[(head.strip(), " < ".join(q[:3]), via)] += 1
        jr = os.path.join(r["dir"], "journal1.txt")
        journal = sum(1 for line in open(jr, errors="replace") if line.startswith("Blocking on")) \
            if os.path.exists(jr) else None
        out.append("**%s**: %d of the run's %s `Blocking on` messages caught under gdb "
                   "(gdb attaches when the measured window opens; the rest printed before)." % (
                       r["name"], len(blocks), journal))
        if sites:
            out += ["", "| Block | Innermost Qt frames | Reached through | Count |", "|---|---|---|---|"]
            for (h, q, via), c in sites.most_common(30):
                out.append("| %s | `%s` | %s | %d |" % (h, q, via, c))
        out.append("")
    return "\n".join(out)


def pmp_table(rs):
    """gdb poor man's profiler: where the GUI thread was, by the innermost
    Qt/driver frames, over every sample."""
    out = []
    for r in rs:
        p = os.path.join(r["dir"], "pmp.txt")
        if not os.path.exists(p):
            continue
        samples = re.split(r"^=== sample \d+ [\d.]+\n", open(p, errors="replace").read(), flags=re.M)[1:]
        chain = collections.Counter()
        for smp in samples:
            names = _named_frames(smp)
            if not names:
                continue
            q = [n for n in names if n.startswith(("Q", "drm", "ioctl"))]
            chain[" < ".join(q[:4]) or names[0]] += 1
        n = sum(chain.values())
        out.append("**%s**: %d native backtraces of the GUI thread (each attach stops the process; "
                   "shares, not rates)." % (r["name"], n))
        out += ["", "| Innermost frames | Samples | Share |", "|---|---|---|"]
        for k, c in chain.most_common(20):
            out.append("| `%s` | %d | %.0f%% |" % (k, c, 100.0 * c / n))
        out.append("")
    return "\n".join(out)


def waits_table(rs):
    """DDB_WAITS: the kernel wait functions the GUI thread slept in, and the
    scheduler's exact split of its time (schedstat)."""
    out = []
    for r in rs:
        w = ddb.summarize_waits(r["recs"])
        if not w:
            continue
        by = collections.defaultdict(float)
        for _, wchan, v in w:
            by[wchan or "?"] += v
        rates = [x for x in ddb.steady_records(r["recs"]) if (x.get("attrib") or {}).get("sched")]
        tot = sum(x["s"] for x in rates)
        line = ""
        if tot:
            acc = [0.0, 0.0, 0.0]
            for x in rates:
                for v in x["attrib"]["sched"].values():
                    for i in range(3):
                        acc[i] += v[i] * x["s"]
            wall, cpu, runq = (a / tot for a in acc)
            line = (" Scheduler (schedstat, exact): on CPU %.0f ms/s, runnable but waiting for a CPU %.1f ms/s, "
                    "asleep %.0f ms/s." % (cpu, runq, wall - cpu - runq))
        out.append("**%s**: sampled sleep by kernel wait function, ms/s.%s" % (r["name"], line))
        out += ["", "| Kernel wait function | ms/s (sampled) |", "|---|---|"]
        for k, v in sorted(by.items(), key=lambda kv: -kv[1])[:8]:
            out.append("| `%s` | %.1f |" % (k, v))
        out.append("")
    return "\n".join(out)


def main(dirs):
    runs = load_runs(dirs)
    plain = [r for r in runs if not re.search(r"-(attrib|drv|gdb|wait|pmp)-", r["config"] + "-")]
    print("# FRAME1 tables\n\nBuilt by `make_tables.py` from the run directories in `raw-*.tgz`.\n")
    print("## Frame rates\n")
    print(rates_table(plain + [r for r in runs if "attrib" in r["config"]]))
    groups = collections.OrderedDict()
    for r in runs:
        if "-attrib-" in r["config"] + "-":
            groups.setdefault(r["config"], []).append(r)
    for cfg, rs in groups.items():
        a = attrib_rows(rs)
        if not a:
            continue
        print("\n## %s: GUI-thread time by cost\n" % cfg)
        print(attrib_table(a))
        print("\n### %s: widgets\n" % cfg)
        print(widget_table(a))
    drv = [r for r in runs if re.search(r"-drv-", r["config"] + "-")]
    gdbr = [r for r in runs if re.search(r"-gdb-", r["config"] + "-")]
    if drv or gdbr:
        print("\n## Driver messages\n")
        print("In-process (the stderr reader; it can see the GUI thread a little after the block, "
              "so read the call site from gdb below):\n")
        print(driver_table(drv))
        print("Native stack at each block (gdb):\n")
        print(gdb_table(gdbr))
    waits = [r for r in runs if re.search(r"-wait-", r["config"] + "-")]
    if waits:
        print("\n## What the GUI thread sleeps in\n")
        print(waits_table(waits))
    pmp = [r for r in runs if re.search(r"-pmp-", r["config"] + "-")]
    if pmp:
        print("\n## Where the GUI thread is (gdb samples)\n")
        print(pmp_table(pmp))


if __name__ == "__main__":
    main(sys.argv[1:])
