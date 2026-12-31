#!/usr/bin/env python3
"""MAPGL1 (AER-9468): the record's tables from pi.sh / bl.sh run directories.

    python3 make_tables.py <runs dir> [<runs dir> ...] > tables.md

A run directory is <bench>-<probe>-<variant>-<displays>-<repeat> (pi.sh's
label); repeats are grouped and shown as min-max. For every group: the map's
paint (every paint key of the map: MovingMap, and the prototype's
MapCPUOverlay and MapGLBase), its paints and layer redraws a second, the main
window's compose, the GUI thread's busy time, SVS frames a second, the GPU's
busy share, and on two displays the second window's map paints. The
prototype's own counters (glstats.jsonl) give its uploads. Per-layer runs
(lay-) add a section table.
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "tools"))
import dual_display_bench as ddb  # noqa: E402

MAP_KEYS = ("paint:MovingMap", "paint:MapCPUOverlay", "paint:MapGLBase")


def rng(vals, fmt="%.1f"):
    vals = [v for v in vals if v is not None]
    if not vals:
        return "-"
    lo, hi = min(vals), max(vals)
    return fmt % lo if abs(hi - lo) < 1e-9 else (fmt + "-" + fmt) % (lo, hi)


def load(d):
    meta = json.load(open(os.path.join(d, "meta.json")))
    recs = ddb.load_jsonl(os.path.join(d, "probe1.jsonl"))
    run = ddb.summarize_run(recs, meta.get("second_content"))
    att = ddb.summarize_attrib(recs) if any(r.get("attrib") for r in recs) else None
    gl = []
    p = os.path.join(d, "glstats.jsonl")
    if os.path.exists(p):
        gl = [json.loads(line) for line in open(p) if line.strip()]
    sysp = os.path.join(d, "sample.jsonl")
    sam = [json.loads(line) for line in open(sysp) if line.strip()] if os.path.exists(sysp) else []
    return meta, run, att, gl, sam


def mean_of(rows, k):
    v = [r[k] for r in rows if isinstance(r.get(k), (int, float))]
    return sum(v) / len(v) if v else None


def gl_rates(gl, secs):
    """Per-window uploads and paint times over the measured span: the last
    record minus the one nearest the warm-up's end, per window."""
    out = {}
    for w in sorted({g["window"] for g in gl}):
        rs = [g for g in gl if g["window"] == w]
        if len(rs) < 2:
            continue
        a, b = rs[max(0, len(rs) - 1 - int(secs // 5))], rs[-1]
        dt = b["t"] - a["t"]
        if dt <= 0:
            continue
        n = b["paints"] - a["paints"]
        nu = b["upload_paints"] - a["upload_paints"]
        ms = b["paint_ms"] - a["paint_ms"]
        ums = b["upload_paint_ms"] - a["upload_paint_ms"]
        out[w] = {"paints_s": n / dt, "ms_s": ms / dt,
                  "uploads_s": (b["uploads"] - a["uploads"]) / dt,
                  "mpx_s": (b["upload_mpx"] - a["upload_mpx"]) / dt,
                  "ms_upload_paint": ums / nu if nu else None,
                  "ms_plain_paint": (ms - ums) / (n - nu) if n - nu else None}
    return out


def main(dirs):
    runs = []
    for top in dirs:
        for d in sorted(glob.glob(os.path.join(top, "*"))):
            if os.path.exists(os.path.join(d, "probe1.jsonl")):
                runs.append(d)
    groups = {}
    for d in runs:
        name = os.path.basename(d)
        m = re.match(r"(?P<bench>[a-z0-9]+)-(?P<probe>[a-z]+)-(?P<var>[a-z]+)-(?P<disp>\dd)-(?P<rep>\w+)$", name)
        if not m:
            continue
        meta, run, att, gl, sam = load(d)
        key = (m["bench"], m["probe"], m["var"], m["disp"], meta.get("tree", "?"))
        groups.setdefault(key, []).append((name, meta, run, att, gl, sam))

    print("## Rates and the map's cost, per configuration\n")
    print("Repeats as min-max. Map ms/s: every paint key of the map (exclusive, FRAME1's probe), so the prototype's")
    print("two children and, in a per-layer run, its named sections are summed. GPU: the share of the time the")
    print("process keeps the GPU's render queue busy (FRAME1's sampler). Temp, throttle and CPU MHz: the run's mean")
    print("(throttle: the share of samples with any throttle flag).\n")
    print("| Bench | Probe | Variant | Displays | Tree | Runs | Map ms/s | Map paints/s | ms a paint | "
          "Compose ms/s | GUI busy ms/s | SVS /s | GPU render % | Second map paints/s | Second window flush + compose ms/s | "
          "Temp C | Throttled | CPU MHz |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for key in sorted(groups):
        rs = groups[key]
        mapms, paints, per, comp, busy, svs, gpu, sec, temp, thr, mhz, sflush = ([] for _ in range(12))
        for name, meta, run, att, gl, sam in rs:
            mp = run["map_paint_fps"]
            paints.append(mp.get("EFIS"))
            sec.append(mp.get("SECOND"))
            svs.append(run["svs_fps"])
            gpu.append(run["gpu_render"])
            temp.append(mean_of(sam, "temp_c"))
            mhz.append(mean_of(sam, "cpu_mhz"))
            thr.append(100.0 * mean_of([{"t": 1.0 if r.get("throttled") else 0.0} for r in sam], "t")
                       if sam else None)
            if att:
                k = att["keys"]
                busy.append(att.get("busy_ms_per_s"))
                ms = sum(v.get("ms_per_s", 0.0) for x, v in k.items()
                         if x in MAP_KEYS or x.startswith("map:"))
                mapms.append(ms)
                n = sum(v for v in mp.values() if v)
                per.append(ms / n if n else None)
                comp.append(k.get("compose_swap:EFIS", {}).get("ms_per_s"))
                if mp.get("SECOND"):
                    sflush.append(sum(k.get(x, {}).get("ms_per_s", 0.0)
                                      for x in ("flush:SECOND", "compose_swap:SECOND")))
        print("| %s | %s | %s | %s | %s | %d | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            key[0], key[1], key[2], key[3], key[4], len(rs), rng(mapms), rng(paints, "%.2f"),
            rng(per, "%.2f"), rng(comp), rng(busy, "%.0f"), rng(svs, "%.2f"), rng(gpu, "%.0f"),
            rng(sec, "%.2f"), rng(sflush), rng(temp), rng(thr, "%.0f%%"), rng(mhz, "%.0f")))

    gls = [(key, rs) for key, rs in sorted(groups.items()) if any(r[4] for r in rs)]
    if gls:
        print("\n## The prototype's GL child (its own counters)\n")
        print("| Bench | Probe | Variant | Displays | Window | GL paints/s | GL paint ms/s | Uploads/s | Upload Mpx/s | "
              "ms a paint with an upload | ms a paint without |")
        print("|---|---|---|---|---|---|---|---|---|---|---|")
        for key, rs in gls:
            per_w = {}
            for name, meta, run, att, gl, sam in rs:
                for w, v in gl_rates(gl, float(meta.get("secs", 90))).items():
                    per_w.setdefault(w, []).append(v)
            for w, vs in sorted(per_w.items()):
                print("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                    key[0], key[1], key[2], key[3], w or "EFIS",
                    rng([v["paints_s"] for v in vs], "%.2f"), rng([v["ms_s"] for v in vs]),
                    rng([v["uploads_s"] for v in vs], "%.2f"), rng([v["mpx_s"] for v in vs], "%.2f"),
                    rng([v["ms_upload_paint"] for v in vs], "%.2f"),
                    rng([v["ms_plain_paint"] for v in vs], "%.2f")))

    lays = [(key, rs) for key, rs in sorted(groups.items()) if key[1] == "lay"]
    for key, rs in lays:
        print("\n## Per-layer split: %s %s %s %s (tree %s)\n" % key)
        rows = {}
        for name, meta, run, att, gl, sam in rs:
            if not att:
                continue
            for k, v in att["keys"].items():
                if k.startswith("map:") or k in MAP_KEYS:
                    rows.setdefault(k, []).append(v)
        print("| Section | ms/s | calls/s | ms a call |")
        print("|---|---|---|---|")
        for k, vs in sorted(rows.items(), key=lambda kv: -max(v["ms_per_s"] for v in kv[1])):
            if max(v["ms_per_s"] for v in vs) < 0.5:
                continue
            print("| %s | %s | %s | %s |" % (k, rng([v["ms_per_s"] for v in vs]),
                                            rng([v["per_s"] for v in vs], "%.2f"),
                                            rng([v["ms_per_call"] for v in vs], "%.2f")))


if __name__ == "__main__":
    main(sys.argv[1:])
