#!/usr/bin/env python3
"""CPU and GPU share of processes over an interval (RND1a bench evidence).

    python3 sample.py SECONDS NAME=PID [NAME=PID ...]   -> one JSON line

CPU is utime+stime from /proc/<pid>/stat, as a percentage of one core. GPU is
the render engine's busy time from the i915 DRM fdinfo (drm-engine-render,
one count per drm-client-id), as a percentage of wall time. No root needed
for processes of the same user; Xorg needs sudo to read.
"""
import glob
import json
import os
import sys
import time

HZ = os.sysconf("SC_CLK_TCK")


def cpu_ticks(pid):
    with open(f"/proc/{pid}/stat") as f:
        parts = f.read().rsplit(")", 1)[1].split()
    return int(parts[11]) + int(parts[12])


def gpu_ns(pid):
    seen = {}
    for path in glob.glob(f"/proc/{pid}/fdinfo/*"):
        try:
            with open(path) as f:
                text = f.read()
        except OSError:
            continue
        if "drm-engine-render" not in text:
            continue
        fields = dict(line.split(":", 1) for line in text.splitlines() if ":" in line)
        client = fields.get("drm-client-id", path).strip()
        seen[client] = int(fields["drm-engine-render"].split()[0])
    return sum(seen.values())


def main():
    secs = float(sys.argv[1])
    procs = dict(a.split("=", 1) for a in sys.argv[2:])
    t0 = time.monotonic()
    a = {n: (cpu_ticks(p), gpu_ns(p)) for n, p in procs.items()}
    time.sleep(secs)
    dt = time.monotonic() - t0
    out = {"s": round(dt, 1), "t": round(time.time(), 1)}
    for n, p in procs.items():
        c, g = cpu_ticks(p), gpu_ns(p)
        out[n] = {"pid": int(p),
                  "cpu_pct": round(100.0 * (c - a[n][0]) / HZ / dt, 1),
                  "gpu_render_pct": round(100.0 * (g - a[n][1]) / 1e9 / dt, 1)}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
