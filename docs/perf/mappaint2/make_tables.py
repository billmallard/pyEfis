#!/usr/bin/env python3
"""MAPPAINT2 (AER-9374, pyEfis#1094): tables.md from the run directories.

    python3 make_tables.py <runs dir> [<runs dir> ...] > tables.md

Run directories are pi.sh/bl.sh's: <bench>-<kind>-<tree>-<repeat>, kind lay
(DDB_MAP_LAYERS), att (FRAME1's attribution) or why (why_patch.py). Repeats
are shown min-max; per-layer rows are the mean of the repeats.
"""
import collections
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import map_table  # noqa: E402

TREES = ("base", "fix1", "fix2", "fix3", "fix4", "final")
STEP = {
    "base": "`dev` + the probe (`6446933c`)",
    "fix1": "1. north-up turn reuses the layer image (`b97ca4df`)",
    "fix2": "2. fixes layer allocations (`d3c9fa77`)",
    "fix3": "3. north-up turn repaints only ownship (`29bfbf0d`)",
    "fix4": "4. radar halo cached (`75aaa326`)",
    "final": "5. a pose already drawn is not drawn again (`c1517224`)",
}
# Runs kept in the raw archive but left out of the tables, with the reason.
EXCLUDE = {
    "beelink-lay-fix4-b": "the gateway's MAPNDMODE was 0 for this run (no ND drawn); another writer, "
                          "fix-gateway not restarted; rerun as -c and -d",
    "beelink-lay-final-b": "as beelink-lay-fix4-b, the next run",
}
NAME = re.compile(r"^(pi5|beelink)-(lay|att|why)-([a-z0-9]+)(?:-([a-z]))?$")


def load(dirs):
    runs = collections.defaultdict(list)
    whys = {}
    for top in dirs:
        for d in sorted(glob.glob(os.path.join(top, "*"))):
            m = NAME.match(os.path.basename(d))
            if os.path.basename(d) in EXCLUDE:
                continue
            if not m or not os.path.exists(os.path.join(d, "probe1.jsonl")):
                continue
            bench, kind, tree, _rep = m.groups()
            if kind == "why":
                p = os.path.join(d, "why.json")
                if os.path.exists(p):
                    whys[(bench, tree)] = json.load(open(p))
                continue
            runs[(bench, kind, tree)].append(map_table.summarize(d))
    return runs, whys


def span(vals, fmt="%.1f"):
    vals = [v for v in vals if v is not None]
    if not vals:
        return "-"
    lo, hi = min(vals), max(vals)
    return fmt % lo if fmt % lo == fmt % hi else (fmt % lo) + "-" + (fmt % hi)


def mean(vals):
    vals = [v for v in vals if v is not None]
    return sum(vals) / len(vals) if vals else None


def redraws_per_s(s):
    for r in s["sections"]:
        if r["key"] == "image redraw (fill, blit)":
            return r["per_s"]
    return 0.0


def step_table(runs, bench):
    out = ["| Step | Runs | Map paint ms/s | ms a paint | Paints/s | Layer redraws/s | SVS /s |",
           "|---|---|---|---|---|---|---|"]
    for tree in TREES:
        rs = runs.get((bench, "lay", tree))
        if not rs:
            continue
        out.append("| %s | %d | %s | %s | %s | %s | %s |" % (
            STEP[tree], len(rs), span([r["map_ms_per_s"] for r in rs]),
            span([r["map_ms_per_paint"] for r in rs], "%.2f"),
            span([r["map_paints_per_s"] for r in rs], "%.2f"),
            span([redraws_per_s(r) for r in rs], "%.2f"),
            span([r["svs_fps"] for r in rs], "%.2f")))
    return out


def layer_table(runs, bench, trees=("base", "final")):
    have = [t for t in trees if runs.get((bench, "lay", t))]
    if not have:
        return []
    rows = collections.defaultdict(dict)
    calls = collections.defaultdict(dict)
    for t in have:
        rs = runs[(bench, "lay", t)]
        acc = collections.defaultdict(list)
        cps = collections.defaultdict(list)
        for r in rs:
            for sec in r["sections"]:
                acc[sec["key"]].append(sec["ms_per_s"])
                cps[sec["key"]].append(sec["per_s"])
        for k, v in acc.items():
            rows[k][t] = mean(v)
            calls[k][t] = mean(cps[k])
    keys = sorted(rows, key=lambda k: -max(rows[k].values()))
    head = "| Section |" + "".join(" %s ms/s | %s calls/s |" % (t, t) for t in have)
    out = [head, "|---|" + "---|---|" * len(have)]
    tot = {t: 0.0 for t in have}
    for k in keys:
        if max(rows[k].values()) < 0.05:
            continue
        cells = ""
        for t in have:
            v = rows[k].get(t)
            tot[t] += v or 0.0
            cells += " %s | %s |" % ("%.1f" % v if v is not None else "-",
                                     "%.2f" % calls[k][t] if v is not None else "-")
        out.append("| %s |%s" % (k, cells))
    out.append("| **Total** |" + "".join(" **%.1f** | |" % tot[t] for t in have))
    return out


def row2_table(runs, bench):
    out = ["| Tree | Runs | Row 2, map paint ms/s | ms a paint | Share of busy | SVS /s | GUI busy ms/s |",
           "|---|---|---|---|---|---|---|"]
    for tree in TREES:
        rs = runs.get((bench, "att", tree))
        if not rs:
            continue
        out.append("| %s | %d | %s | %s | %s | %s | %s |" % (
            STEP[tree], len(rs), span([r["map_ms_per_s"] for r in rs]),
            span([r["map_ms_per_paint"] for r in rs], "%.2f"),
            span([100.0 * r["map_ms_per_s"] / r["busy_ms_per_s"] for r in rs], "%.1f%%"),
            span([r["svs_fps"] for r in rs], "%.2f"), span([r["busy_ms_per_s"] for r in rs], "%.0f")))
    return out


def why_table(whys):
    out = ["| Bench, tree | Seconds | Layer redraws | Reuses | Redraws by what changed (top 4) |",
           "|---|---|---|---|---|"]
    for (bench, tree), d in sorted(whys.items(), key=lambda kv: (kv[0][0], TREES.index(kv[0][1]))):
        top = sorted(d["changed"].items(), key=lambda kv: -kv[1])[:4]
        out.append("| %s %s | %.0f | %d | %d | %s |" % (
            bench, tree, d["secs"], d["redraws"], d["reuses"],
            "; ".join("%s: %d" % (k, v) for k, v in top)))
    return out


def main(dirs):
    runs, whys = load(dirs)
    print("# MAPPAINT2 tables\n")
    print("Built by `make_tables.py` from the run directories in `raw-*.tgz`. Repeats min-max.\n")
    for k, why in EXCLUDE.items():
        print("- Left out: `%s`: %s." % (k, why))
    print()
    for bench, title in (("pi5", "Pi 5"), ("beelink", "Beelink")):
        st = step_table(runs, bench)
        if len(st) > 2:
            print("## %s: map paint per step (per-layer probe runs)\n" % title)
            print("\n".join(st) + "\n")
        lt = layer_table(runs, bench)
        if lt:
            print("## %s: per layer, base and final (mean of the repeats)\n" % title)
            print("\n".join(lt) + "\n")
        rt = row2_table(runs, bench)
        if len(rt) > 2:
            print("## %s: FRAME1 row 2 (plain attribution runs)\n" % title)
            print("\n".join(rt) + "\n")
    if whys:
        print("## What forced each layer redraw (`why_patch.py`)\n")
        print("\n".join(why_table(whys)) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
