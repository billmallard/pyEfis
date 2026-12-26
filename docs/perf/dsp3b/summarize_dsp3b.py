#!/usr/bin/env python3
"""DSP3b (AER-8906): the Pi runs through DSP3j's summarize_run, the second
display being pyEfis's own window EFIS_MFD. summarize_dsp3b.py <repo> <runs>"""
import json, os, sys
repo, runs = sys.argv[1:]
sys.path.insert(0, os.path.join(repo, "tools"))
import dual_display_bench as ddb
out = {}
for name in sorted(os.listdir(runs)):
    d = os.path.join(runs, name)
    p = os.path.join(d, "probe1.jsonl")
    if not os.path.exists(p):
        continue
    meta = json.load(open(os.path.join(d, "meta.json")))
    recs = [json.loads(l) for l in open(p) if l.strip()]
    s = ddb.summarize_run(recs, meta.get("second_content"), second_window="EFIS_MFD")
    out[name] = {k: s.get(k) for k in ("seconds", "rev", "svs_fps", "main_air", "main_air_slowest",
                                        "second_metric", "second_slowest", "gap_p50_ms", "gap_p95_ms",
                                        "gap_max_ms", "gui_busy", "gui_cpu", "proc_cpu", "gpu_render")}
    out[name]["window_fps"] = {w: v["fps"] for w, v in s["windows"].items()}
    out[name]["content"] = meta.get("second_content")
json.dump(out, sys.stdout, indent=1)
