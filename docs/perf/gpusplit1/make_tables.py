#!/usr/bin/env python3
"""GPUSPLIT1 (pyEfis#1161): the tables of README.md from the run directories.

    python3 docs/perf/gpusplit1/make_tables.py <pi runs dir> [<beelink runs dir>] \
        --json summary.json > tables.md

Per run: the SVS frame rate (probe), pyEfis's GPU time from the V3D job trace
(union of the queues, and their plain sum) or, where there is no trace (the
Beelink), from the probe's fdinfo counters; the compositor's GPU time; the GPU
clock and throttle flags. A configuration's repeats are averaged and their
range kept. "ms/frame" is GPU ms per second over SVS frames per second.
"""
import argparse
import collections
import glob
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "tools"))
import dual_display_bench as ddb  # noqa: E402

PX = {"": 1920 * 1200, "size1600": 1600 * 1000, "size1280": 1280 * 800}
AI_PX = {k: v * 130 // 200 for k, v in PX.items()}   # the AI spans 130 of 200 columns


def run_numbers(d):
    meta = json.load(open(os.path.join(d, "meta.json")))
    probes = sorted(glob.glob(os.path.join(d, "probe*.jsonl")))
    if not probes:
        return None
    s = ddb.summarize_run(ddb.load_jsonl(probes[0]), meta.get("second_content"))
    sysd = ddb._sys_summary(d)
    out = {"dir": os.path.basename(d), "config": meta["config"], "svs_fps": s["svs_fps"],
           "gpu_mhz": sysd.get("gpu_mhz"), "temp_c": sysd.get("temp_c"),
           "throttled_any": sysd.get("throttled_any"), "server_gpu_pct": sysd.get("server_gpu"),
           "fdinfo_all_pct": s["gpu_all"], "fdinfo_render_pct": s["gpu_render"],
           "windows": {w: v.get("fps") for w, v in s["windows"].items()}}
    tj = os.path.join(d, "gputrace.txt.json")
    if os.path.exists(tj):
        t = json.load(open(tj))
        py = [v for k, v in t["procs"].items() if k.startswith("python")]
        lab = [v for k, v in t["procs"].items() if k.startswith("labwc")]
        other = {k: v["union"] for k, v in t["procs"].items()
                 if not k.startswith(("python", "labwc"))}
        p = py[0] if py else {}
        out.update(trace=True, py_union=p.get("union"), py_sum=p.get("sum"), py_bin=p.get("bin"),
                   py_render=p.get("render"), py_tfu=p.get("tfu", 0.0), py_overlap=p.get("overlap"),
                   py_kinds=p.get("kinds", [])[:6], server_union=lab[0]["union"] if lab else 0.0,
                   other_union=other, all_union=t["all"].get("union"),
                   trace_clock=t.get("gpu_clock_mhz"))
    else:
        out.update(trace=False, py_union=None, py_sum=10.0 * s["gpu_all"] if s["gpu_all"] else None,
                   server_union=10.0 * sysd["server_gpu"] if sysd.get("server_gpu") is not None else None)
    gpu = out["py_union"] if out["py_union"] is not None else out["py_sum"]
    out["gpu_ms_s"] = gpu
    out["ms_per_frame"] = round(gpu / s["svs_fps"], 2) if gpu and s["svs_fps"] else None
    srv = out.get("server_union")
    out["server_ms_per_frame"] = round(srv / s["svs_fps"], 2) if srv is not None and s["svs_fps"] else None
    return out


def group(dirs):
    g = collections.OrderedDict()
    for d in dirs:
        r = run_numbers(d)
        if r is None:
            continue
        g.setdefault(r["config"], []).append(r)
    rows = collections.OrderedDict()
    for cfg, runs in g.items():
        row = {"config": cfg, "n": len(runs), "runs": runs}
        for k in ("svs_fps", "gpu_ms_s", "ms_per_frame", "py_sum", "py_union", "py_bin", "py_render",
                  "py_overlap", "server_union", "server_ms_per_frame", "gpu_mhz", "temp_c",
                  "throttled_any", "fdinfo_all_pct"):
            vals = [r.get(k) for r in runs if r.get(k) is not None]
            row[k] = round(statistics.mean(vals), 2) if vals else None
            row[k + "_range"] = (min(vals), max(vals)) if vals else None
        rows[cfg] = row
    return rows


def f(v, n=1):
    return "-" if v is None else ("%%.%df" % n) % v


def rng(row, k, n=1):
    r = row.get(k + "_range")
    if not r:
        return "-"
    return f(row[k], n) if r[0] == r[1] else "%s (%s-%s)" % (f(row[k], n), f(r[0], n), f(r[1], n))


def table_runs(rows, bench):
    print("\n### %s: every configuration\n" % bench)
    print("| Config | Runs | SVS/s | pyEfis GPU ms/s | ms per SVS frame | queue sum ms/s | overlap ms/s "
          "| compositor ms/s | GPU MHz | max temp C | throttled |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for cfg, r in rows.items():
        print("| %s | %d | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            cfg, r["n"], rng(r, "svs_fps"), rng(r, "gpu_ms_s"), rng(r, "ms_per_frame", 2),
            rng(r, "py_sum"), rng(r, "py_overlap"), rng(r, "server_union"), rng(r, "gpu_mhz", 0),
            f(r["temp_c_range"][1] if r.get("temp_c_range") else None), f(r["throttled_any"], 0)))


def table_kinds(rows, bench, cfgs):
    print("\n### %s: pyEfis's render jobs by kind (render-list length)\n" % bench)
    print("| Config | Kind (RCL bytes) | Jobs/s | Render ms per job | p95 | Bin ms per job | Render ms/s |")
    print("|---|---|---|---|---|---|---|")
    for cfg in cfgs:
        if cfg not in rows:
            continue
        run = rows[cfg]["runs"][0]
        for k in run.get("py_kinds", [])[:5]:
            print("| %s (%s) | %s | %s | %s | %s | %s | %s |" % (
                cfg, run["dir"], k["rcl"], k["per_s"], k["render_ms"], k["render_p95_ms"], k["bin_ms"],
                k["render_ms_per_s"]))


def split(rows, prefix, bench):
    base = rows.get(prefix + "base")
    if not base:
        return
    b = base["ms_per_frame"]
    print("\n### %s: the split by difference (ms of GPU per SVS frame)\n" % bench)
    print("| Part switched off | Config | SVS/s | ms per frame | Part's cost (base minus this) |")
    print("|---|---|---|---|---|")
    print("| nothing (base) | %sbase | %s | %s | - |" % (prefix, f(base["svs_fps"]), f(b, 2)))
    for part in ("svs", "terrain", "svsover", "water", "roads", "runways", "aiover", "svs-aiover"):
        r = rows.get(prefix + "off-" + part)
        if r and r["ms_per_frame"] is not None:
            print("| %s | %soff-%s | %s | %s | %s |" % (part, prefix, part, f(r["svs_fps"]),
                                                        f(r["ms_per_frame"], 2), f(b - r["ms_per_frame"], 2)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    out = {}
    for top in a.dirs:
        runs = sorted(d for d in glob.glob(os.path.join(top, "*")) if os.path.isdir(d)
                      and not os.path.basename(d).split("-", 1)[1].startswith(("smoke", "cap")))
        if not runs:
            continue
        bench = os.path.basename(runs[0]).split("-")[0]
        rows = group(runs)
        out[bench] = rows
        prefix = bench + "-"
        print("\n## %s\n" % bench)
        table_runs(rows, bench)
        split(rows, prefix, bench)
        table_kinds(rows, bench, [prefix + c for c in ("base", "off-svs", "off-aiover", "off-svs-aiover",
                                                       "msaa1", "six", "size1280", "lever-lowres50")])
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(out, fh, indent=1)


if __name__ == "__main__":
    main()
