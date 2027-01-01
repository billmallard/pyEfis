#!/usr/bin/env python3
"""MEMSTALL1 sampler: 10 Hz, one JSON line per sample.

Per thread of pyEfis (the unit's python) and labwc: state, utime, stime,
wchan, syscall nr.  System: selected /proc/vmstat counters, CMA, cpu freq,
V3D engine time per fd of both processes.  Standard library only.
"""
import glob
import json
import os
import sys
import time

VMSTAT = ("nr_free_cma", "pgmigrate_success", "pgmigrate_fail",
          "compact_stall", "compact_isolated", "compact_success", "compact_fail",
          "cma_alloc_success", "cma_alloc_fail", "pgfault", "pgmajfault",
          "allocstall_normal", "allocstall_movable", "pgscan_direct",
          "pgsteal_direct", "numa_hit", "numa_miss", "numa_foreign",
          "numa_interleave", "nr_dirty", "nr_writeback")


def rd(p):
    try:
        with open(p) as f:
            return f.read()
    except Exception:
        return None


def threads(pid):
    out = {}
    for t in glob.glob("/proc/%d/task/*" % pid):
        tid = t.rsplit("/", 1)[1]
        st = rd(t + "/stat")
        if not st:
            continue
        rest = st[st.rindex(")") + 2:].split()
        sc = rd(t + "/syscall") or ""
        out[tid] = {"c": (rd(t + "/comm") or "").strip(), "s": rest[0],
                    "u": int(rest[11]), "k": int(rest[12]),
                    "cpu": int(rest[36]),
                    "w": (rd(t + "/wchan") or "").strip(),
                    "sc": sc.split()[0] if sc else ""}
    return out


def drm(pid):
    tot = {}
    for f in glob.glob("/proc/%d/fdinfo/*" % pid):
        s = rd(f)
        if not s or "drm-driver:\tv3d" not in s:
            continue
        cid = None
        for ln in s.splitlines():
            if ln.startswith("drm-client-id:"):
                cid = ln.split()[1]
        for ln in s.splitlines():
            if ln.startswith("drm-engine-") or ln.startswith("drm-total-memory"):
                k, v = ln.split(":", 1)
                tot["%s:%s" % (cid, k)] = int(v.split()[0])
    return tot


def vm():
    d = {}
    for ln in (rd("/proc/vmstat") or "").splitlines():
        k, v = ln.split()
        if k in VMSTAT:
            d[k] = int(v)
    for ln in (rd("/proc/meminfo") or "").splitlines():
        if ln.startswith(("CmaFree", "MemFree", "Dirty")):
            k, v = ln.split(":")
            d[k] = int(v.split()[0])
    return d


def find(pattern):
    pids = []
    for p in glob.glob("/proc/[0-9]*/cmdline"):
        c = (rd(p) or "").replace("\0", " ")
        if pattern(c):
            pids.append(int(p.split("/")[2]))
    return pids


def main():
    secs = float(sys.argv[1])
    pat = sys.argv[2] if len(sys.argv) > 2 else None
    end = time.time() + secs
    while time.time() < end:
        t0 = time.time()
        py = find(lambda c: (pat in c and "systemd-run" not in c and "sampler.py" not in c) if pat else
                  c.startswith("/home/wpballard/pyEfis/.venv/bin/python pyEfis.py"))
        lw = find(lambda c: c.startswith("/usr/bin/labwc"))
        bw = find(lambda c: " membw " in c and "dual_display_bench" in c)
        rec = {"t": round(t0, 2), "mono": round(time.monotonic(), 2),
               "vm": vm(),
               "freq": [int(rd(f) or 0) for f in sorted(glob.glob(
                   "/sys/devices/system/cpu/cpu[0-9]/cpufreq/scaling_cur_freq"))],
               "py": {p: {"th": threads(p), "drm": drm(p)} for p in py},
               "lw": {p: {"th": threads(p), "drm": drm(p)} for p in lw},
               "bw": {p: {"th": threads(p)} for p in bw}}
        print(json.dumps(rec), flush=True)
        time.sleep(max(0.0, 0.1 - (time.time() - t0)))


if __name__ == "__main__":
    main()
