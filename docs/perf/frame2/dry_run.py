#!/usr/bin/env python3
"""FRAME2 (pyEfis#1078): the dry run of the baseline's two worse-figure paths,
on the real first ledger entries.

Takes one scene's first entry as the baseline, makes a "next week" entry from
it with one judged figure worse by SCALE (the same commit's figures, scaled,
so nothing else moves), and judges it twice through the routine's own code:

  A. a merged PR declared the cost: the baseline moves and names the PR;
  B. no PR declared it: the baseline holds and an issue is drafted naming
     the commit range.

  python3 docs/perf/frame2/dry_run.py first-entries.jsonl [scene] [bench] [metric] [scale]

Prints markdown (dry-run.md) and writes the drafted issue to dry-run-issue.json
next to the input, which the routine's filing step then posts for real."""
import copy
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import frame2  # noqa: E402

path = sys.argv[1]
scene = sys.argv[2] if len(sys.argv) > 2 else "pfd-map"
bench = sys.argv[3] if len(sys.argv) > 3 else "pi5"
metric = sys.argv[4] if len(sys.argv) > 4 else "second"
scale = float(sys.argv[5]) if len(sys.argv) > 5 else 0.8

ledger = frame2.parse_ledger_text(open(path).read())
base = next(e for e in ledger if e["scene"] == scene and e["bench"] == bench)
assert base.get("accepted"), "the first entry must be an accepted baseline"
nxt = copy.deepcopy(base)
nxt["rev"] = "d" * 40
# A real week measures new code, so its src/ tree differs from the baseline's.
nxt["pins"]["src_tree"] = "e" * 40
nxt["date"] = "dry-run"
nxt.pop("accepted", None)
nxt.pop("basis", None)
for r in nxt["repeats"]:
    r[metric] = round(r[metric] * scale, 2)
nxt["worst"] = frame2.worst(nxt["repeats"])
change = round(nxt["worst"][metric] - base["worst"][metric], 2)
thr, sp, n = frame2.threshold(ledger, bench, metric)

declared = {"number": 9001, "title": "DRY RUN: a change that costs %s frames" % scene,
            "body": "Perf-cost: %s %s %s %+.1f -- dry run of the declared path" % (scene, bench, metric, change)}
undeclared = {"number": 9002, "title": "DRY RUN: a change that says nothing", "body": "No declaration."}

out = ["# FRAME2 dry run: the two worse-figure paths", "",
       "Baseline: the first `%s` entry on the %s, `%s` %s, worst repeat **%s**. "
       "Next week's entry: the same figures with `%s` scaled by %.2f, worst **%s** (%+.2f). "
       "Threshold on this bench for `%s`: %.1f%% (twice the largest repeat spread, %.1f%%, over %d pairs)."
       % (scene, bench, base["rev"][:10], metric, base["worst"][metric], metric, scale,
          nxt["worst"][metric], change, metric, 100 * thr, 100 * sp, n), ""]
for name, prs in (("A. Declared by a merged PR", [declared]), ("B. Declared by no PR", [undeclared])):
    v, e = frame2.judge_entry(nxt, base, ledger, prs)
    if metric not in v["metrics"]:
        sys.exit("dry run: %s was not judged (status: %s)" % (metric, v["status"]))
    after = frame2.baselines(ledger + [e])[(scene, bench)]
    out += ["## " + name, "", "PR body: `%s`" % prs[0]["body"], "",
            "- Call on `%s`: **%s**" % (metric, v["metrics"][metric]["call"]),
            "- Status: %s" % v["status"],
            "- Accepted as the new baseline: %s; the baseline is now `%s`" % (e["accepted"], after["rev"][:10]),
            "- Ledger basis: %s" % e.get("basis", "-"),
            "- Issues drafted: %d" % len(v["issues"]), ""]
    if v["issues"]:
        out += ["Drafted issue title: **%s**" % v["issues"][0]["title"], "", "```", v["issues"][0]["body"], "```", ""]
        with open(os.path.join(os.path.dirname(os.path.abspath(path)), "dry-run-issue.json"), "w") as fh:
            json.dump(v["issues"][0], fh, indent=1)
print("\n".join(out))
