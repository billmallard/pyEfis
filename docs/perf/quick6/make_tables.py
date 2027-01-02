"""QUICK6 (AER-9706): the probe results as tables.

    python3 docs/perf/quick6/make_tables.py <beelink run dir> <pi5 run dir> > docs/perf/quick6/results.md

Each run dir holds one <label>.jsonl per probe run (tools/quick6/bl.sh,
pi.sh). Labels are <platform>-<case>[-basic|-live|...].
"""

import json
import os
import sys

COLUMNS = [
    # (heading, bench, label prefix)
    ("Beelink X11", "beelink", "x11-"),
    ("Pi labwc", "pi5", "labwc-"),
    ("Pi eglfs", "pi5", "eglfs-"),
    ("Beelink offscreen", "beelink", "offscreen-"),
    ("Beelink llvmpipe", "beelink", "llvmpipe-"),
]
CASES = ["gl-node", "gl-node-basic", "gl-underlay", "gl-fbo", "gl-fbo-basic", "effects",
         "text", "builder", "input", "input-live", "windows", "windows-two",
         "windows-pyefis-kms"]


def load(run):
    out = {}
    for f in sorted(os.listdir(run)):
        if f.endswith(".jsonl"):
            recs = [json.loads(line) for line in open(os.path.join(run, f)) if line.startswith("{")]
            out[f[:-6]] = recs
    return out


def main():
    runs = {"beelink": load(sys.argv[1]), "pi5": load(sys.argv[2])}
    print("# QUICK6 probe results\n")
    print("Built by `docs/perf/quick6/make_tables.py` from `raw-beelink.tgz` and `raw-pi5.tgz`.")
    print("`pass` / **FAIL**, with the probe's detail under each table. An empty cell: not run there.\n")
    for case in CASES:
        cols = []
        for head, bench, pre in COLUMNS:
            recs = runs[bench].get(pre + case)
            if recs:
                cols.append((head, recs))
        if not cols:
            continue
        summ = [next((r for r in recs if r.get("summary")), {}) for _, recs in cols]
        print("## `%s`\n" % case)
        print("| Check | " + " | ".join(h for h, _ in cols) + " |")
        print("|---|" + "---|" * len(cols))
        names = []
        for _, recs in cols:
            for r in recs:
                if not r.get("summary") and r["check"] not in names:
                    names.append(r["check"])
        for n in names:
            cells = []
            for _, recs in cols:
                r = next((x for x in recs if x.get("check") == n), None)
                cells.append("" if r is None else ("pass" if r["ok"] else "**FAIL**"))
            print("| %s | %s |" % (n, " | ".join(cells)))
        print("| *runtime* | %s |" % " | ".join(
            "%s, PyQt %s / Qt %s, %s, loop %s" % (s.get("platform"), s.get("pyqt"), s.get("qt"),
                                                  s.get("backend"), s.get("render_loop"))
            for s in summ))
        print()
        for (head, recs) in cols:
            for r in recs:
                if not r.get("summary") and r.get("detail"):
                    d = r["detail"].replace("\n", " ").replace("|", "/")
                    if len(d) > 300:
                        d = d[:300] + "..."
                    print("- %s, %s: %s" % (head, r["check"], d))
        print()


if __name__ == "__main__":
    main()
