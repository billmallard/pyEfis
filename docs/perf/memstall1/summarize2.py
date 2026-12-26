"""MEMSTALL2 (AER-9081): one line per memstall2.sh run directory.

    python3 summarize2.py <run dir>...

Kills come from the supervisor's kill record, restarts from run.log.  The
longest gap is the freeze monitor's own (frame_monitor_stats.json, the number the 3 s kill
line is measured against), and the probe's 10 ms GUI timer gives a second
reading split by phase.  The probe's queued-call time shows whether FIX value
coalescing was on.
"""
import json
import os
import re
import sys


def phase_of(t, ls, le):
    if ls is None or t < ls:
        return "before"
    if le is None or t <= le + 10:  # a record emitted just after the load covers it
        return "load"
    return "after"


def summarize(d):
    log = open(os.path.join(d, "run.log")).read()
    num = lambda k: float(m.group(1)) if (m := re.search(k + r" ([0-9.]+)", log)) else None
    ls, le = num("load_start"), num("load_end")
    m = re.search(r"NRestarts=(\d+)", log)
    restarts = int(m.group(1)) if m else None
    head = log.splitlines()[0]
    # The supervisor's kill record: a scratch XDG_STATE_HOME per run, so
    # every kill in it is this run's.
    fm = {}
    fp = os.path.join(d, "state", "pyefis", "frame_monitor.json")
    if os.path.exists(fp):
        fm = json.load(open(fp))
    kills = fm.get("kills", [])
    stats = {}
    sp = os.path.join(d, "state", "pyefis", "frame_monitor_stats.json")
    if os.path.exists(sp):
        stats = json.load(open(sp))
    gaps = {"before": [], "load": [], "after": []}
    meta = {"before": [], "load": [], "after": []}
    svs = {"before": [], "load": [], "after": []}
    starts = 0
    for line in open(os.path.join(d, "probe.jsonl")):
        r = json.loads(line)
        if r.get("ev") == "start":
            starts += 1
        if "gaps_ms" not in r:
            continue
        p = phase_of(r["t"], ls, le)
        gaps[p] += r["gaps_ms"]
        meta[p].append(r.get("metacall_ms_per_s") or 0)
        svs[p].append(r.get("svs_fps") or 0)
    mx = lambda v: round(max(v) / 1000, 2) if v else None
    mean = lambda v: round(sum(v) / len(v), 1) if v else None
    return {
        "run": os.path.basename(d.rstrip("/")), "head": head, "restarts": restarts,
        "kills": len(kills), "kill_gap_s": fm.get("last_gap_s") if kills else None, "probe_starts": starts,
        "monitor_max_gap_s": stats.get("max_gap_s"),
        "monitor_gaps_over_0_5_s": stats.get("gaps_over_0_5_s"),
        "probe_max_gap_s": {k: mx(v) for k, v in gaps.items()},
        "metacall_ms_per_s": {k: mean(v) for k, v in meta.items()},
        "svs_fps": {k: mean(v) for k, v in svs.items()},
    }


if __name__ == "__main__":
    for d in sys.argv[1:]:
        print(json.dumps(summarize(d)))
