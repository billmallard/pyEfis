#!/usr/bin/env python3
"""BRF26 (AER-8967) perf A/B: moving-map paint p95 at 40 NM, airways from
NASR ``awy_segments`` (arm ``nasr``) vs the CIFP procedures pack (arm
``cifp``). Only the widget options differ between the arms.

The measurement is ``tests/perf/measure.py`` ``measure_paint_p95``, the
map_gesture_perf_plan section 5 row "map paint p95 @ 40 NM, all layers"
(Raleigh, 650x1040, the MP7 3 s 60 Hz rotate sweep), with the airways layer
switched on. Two layer sets:

``section5``  the row's own set (terrain + water) plus navaids and airways.
``all``       every data layer the bench has a pack for: also airports,
              fixes, airspace and roads.

Runs alternate nasr, cifp, nasr, cifp ... so a load change on the box hits
both arms. Paths are the bench's installed packs.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. python3 \\
        docs/aer-8967-evidence/paint_ab.py --reps 5 --out ab.json
"""
import argparse
import json
import statistics
import sys

from tests.perf import measure as M

D = "/data/makerplane-data"
TILES = D + "/terrain/tiles"
WATER = D + "/water/current/water.sqlite"


def _options(arm, layers):
    opts = dict(layer_navaids=True, layer_airways=True,
                navaid_db_path=D + "/navaids/current/navaids.sqlite")
    if arm == "cifp":
        opts["procedures_db_path"] = D + "/procedures/current/procedures.sqlite"
    if layers == "all":
        opts.update(layer_airports=True,
                    nasr_db_path=D + "/navdata/current/airports.sqlite",
                    layer_fixes=True, layer_airspace=True,
                    airspace_db_path=D + "/airspace/current/airspace.sqlite",
                    highway_db_path=D + "/highways/current/highways.sqlite")
    return opts


def run(bench, app, arm, layers):
    build = bench.build_widget
    made = []

    def wrapped(args):
        w = build(args)
        for k, v in _options(arm, layers).items():
            setattr(w, k, v)
        made.append(w)
        return w

    bench.build_widget = wrapped
    try:
        r = M.measure_paint_p95(bench, app, "raleigh", TILES, WATER)
    finally:
        bench.build_widget = build
    # What the airways layer drew from, and how many segments.
    awy = next(lay for lay in made[0]._layers if lay.id == "airways")
    snap = awy._snap[1] if awy._snap else []
    return dict(arm=arm, layers=layers, p95_ms=r["paint_ms_p95_40nm"],
                paints=r["paint_count"],
                source="cifp" if awy._graph is not None else "nasr",
                airway_segments=len(snap),
                active_layers=sorted(lay.id for lay in made[0]._layers))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--layers", default="section5,all")
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    from PyQt6.QtWidgets import QApplication
    bench = M.load_bench()
    lat, lon = M.SCENES["raleigh"]["lat"], M.SCENES["raleigh"]["lon"]
    bench._bootstrap_fix_db(lat, lon, 90.0, 3000.0)
    app = QApplication.instance() or QApplication([])
    results = []
    for layers in a.layers.split(","):
        for rep in range(a.reps):
            for arm in ("nasr", "cifp"):
                r = run(bench, app, arm, layers)
                r["rep"] = rep
                results.append(r)
                print("%-8s %d %s p95=%.2f ms paints=%d segs=%d src=%s" % (
                    layers, rep, arm, r["p95_ms"], r["paints"],
                    r["airway_segments"], r["source"]), file=sys.stderr)
    summary = {}
    for layers in a.layers.split(","):
        for arm in ("nasr", "cifp"):
            v = [r["p95_ms"] for r in results
                 if r["layers"] == layers and r["arm"] == arm]
            summary["%s/%s" % (layers, arm)] = dict(
                median_p95_ms=round(statistics.median(v), 2),
                max_p95_ms=round(max(v), 2), runs=[round(x, 2) for x in v])
    out = dict(rev=bench._git_rev(), results=results, summary=summary)
    if a.out:
        with open(a.out, "w") as f:
            f.write(json.dumps(out, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
