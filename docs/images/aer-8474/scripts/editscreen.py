#!/usr/bin/env python3
"""editscreen.py FILE on|off : set the moving_map's chart, perf and ladder
options for the AER-8474 run, replacing any existing line for those keys.
Text edit of the one moving_map's options block (keeps the file's layout)."""
import sys
p, mode = sys.argv[1], sys.argv[2]
SET = {"map_perf_log": "true",
       "layer_charts": "true" if mode == "on" else "false",
       "charts_path": "/data/makerplane-data/charts/current",
       "range_ladder": "2,5,10,20,40"}
lines = open(p).read().split("\n")
start = next(i for i, l in enumerate(lines) if l.strip() == "- type: moving_map")
opt = next(i for i in range(start + 1, len(lines)) if lines[i].strip() == "options:")
ind = len(lines[opt + 1]) - len(lines[opt + 1].lstrip())
end = opt + 1
while end < len(lines) and (lines[end].strip() == "" or
                            len(lines[end]) - len(lines[end].lstrip()) >= ind):
    end += 1
body = [l for l in lines[opt + 1:end] if l.strip().split(":")[0] not in SET]
body = [" " * ind + "%s: %s" % kv for kv in SET.items()] + body
open(p, "w").write("\n".join(lines[:opt + 1] + body + lines[end:]))
