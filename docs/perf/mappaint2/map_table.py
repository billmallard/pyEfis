#!/usr/bin/env python3
"""MAPPAINT2 (AER-9374, pyEfis#1094): the moving map's paint by layer.

    python3 map_table.py <run dir> [<run dir> ...]

Each run directory is one tools/dual_display_bench.sh run. For a DDB_MAP_LAYERS
run, prints the map's 'map:*' sections and what is left in 'paint: MovingMap',
as ms of GUI thread per second and ms per map paint. For any DDB_ATTRIB run,
prints FRAME1's row 2 (paint: MovingMap with everything nested in it) and the
SVS rate. --json prints the same as one JSON object per run.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "tools"))
import dual_display_bench as ddb  # noqa: E402

MAP = "paint:MovingMap"


def summarize(d):
    meta = json.load(open(os.path.join(d, "meta.json")))
    recs = ddb.load_jsonl(os.path.join(d, "probe1.jsonl"))
    a = ddb.summarize_attrib(recs)
    run = ddb.summarize_run(recs)
    keys = a.get("keys", {})
    paints = (keys.get(MAP) or {}).get("per_s") or 0.0
    sections = {k: v for k, v in keys.items() if k.startswith("map:")}
    total = (keys.get(MAP) or {}).get("ms_per_s", 0.0) + sum(v["ms_per_s"] for v in sections.values())
    rows = []
    for k, v in sorted(sections.items(), key=lambda kv: -kv[1]["ms_per_s"]):
        rows.append({"key": k[4:], "ms_per_s": v["ms_per_s"], "cpu_ms_per_s": v["cpu_ms_per_s"],
                     "per_s": v["per_s"], "ms_per_call": v["ms_per_call"],
                     "ms_per_map_paint": round(v["ms_per_s"] / paints, 2) if paints else None})
    if MAP in keys:
        v = keys[MAP]
        rows.append({"key": "rest of the paint (ownship, chip, painter)", "ms_per_s": v["ms_per_s"],
                     "cpu_ms_per_s": v["cpu_ms_per_s"], "per_s": v["per_s"],
                     "ms_per_call": v["ms_per_call"],
                     "ms_per_map_paint": round(v["ms_per_s"] / paints, 2) if paints else None})
    return {"run": os.path.basename(d.rstrip("/")), "rev": meta.get("rev", "")[:8],
            "tree": meta.get("tree"), "svs_fps": a.get("svs_fps"), "busy_ms_per_s": a.get("busy_ms_per_s"),
            "map_paints_per_s": paints, "map_ms_per_s": round(total, 1),
            "map_ms_per_paint": round(total / paints, 2) if paints else None,
            "unexplained_busy_ms_per_s": a.get("unexplained_busy_ms_per_s"),
            "svs_fps_run": run.get("svs_fps"), "sections": rows}


def main(argv):
    as_json = "--json" in argv
    for d in [x for x in argv if x != "--json"]:
        s = summarize(d)
        if as_json:
            print(json.dumps(s))
            continue
        print("## %s (%s, rev %s)\n" % (s["run"], s["tree"], s["rev"]))
        print("Map paint %.1f ms/s at %.2f paints/s = **%.2f ms a paint**. SVS %.2f/s, busy %.0f ms/s, "
              "unexplained %.1f ms/s.\n" % (s["map_ms_per_s"], s["map_paints_per_s"],
                                           s["map_ms_per_paint"] or 0, s["svs_fps"] or 0,
                                           s["busy_ms_per_s"] or 0, s["unexplained_busy_ms_per_s"] or 0))
        if len(s["sections"]) > 1:
            print("| Section | ms/s | CPU ms/s | calls/s | ms/call | ms per map paint |")
            print("|---|---|---|---|---|---|")
            for r in s["sections"]:
                print("| %s | %.1f | %.1f | %.2f | %s | %s |" % (
                    r["key"], r["ms_per_s"], r["cpu_ms_per_s"], r["per_s"],
                    "%.2f" % r["ms_per_call"] if r["ms_per_call"] is not None else "-",
                    "%.2f" % r["ms_per_map_paint"] if r["ms_per_map_paint"] is not None else "-"))
            print()


if __name__ == "__main__":
    main(sys.argv[1:])
