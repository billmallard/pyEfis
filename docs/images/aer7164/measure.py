#!/usr/bin/env python3
"""Tolerance-bounded inland water: Pi timing and per-row probe (AER-7164).

Inputs are two Tennessee rebuilds of the OSM inland-water layer with the
water-na recipe (``--max-vertices 32 --min-area-km2 0.05 --keep-fclass water
reservoir``): ``tn_dev.sqlite`` from the dev builder (per-ring vertex cap)
and ``tn_tol40.sqlite`` from this branch (40 m tolerance). The timing reuses
the AER-4669 harness (``docs/images/aer4669/measure.py``) unchanged: the
moving map's ``TerrainLayer._render`` on a 600 x 600 window, flat land,
interleaved A/B so drift lands on both.

Subcommands::

    timing DB_DIR [REPS]   query + raster timing, dev vs tol40
    rows   DB...           Fort Loudoun / Melton Hill rows, v/km of shore

Run with ``QT_QPA_PLATFORM=offscreen PYTHONPATH=src``.
"""
import importlib.util
import math
import sqlite3
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "aer4669_measure", _HERE.parent / "aer4669" / "measure.py")
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)

# Dense scenes: 20 NM is the widest range at which polygons draw over a
# terrain pack with a water mask. Each window holds Fort Loudoun, Melton
# Hill, Watts Bar / Tellico and Norris arms.
TIMING = {
    "buzby_20nm": (35.8712, -83.9238, 20.0, "tn"),
    "yobud_20nm": (35.9730, -84.2334, 20.0, "tn"),
}
# Row probes: the min-corner of each lake's bbox in the built pack.
LAKES = {"Fort Loudoun": (35.7406637, -84.2450604),
         "Melton Hill": (35.8734812, -84.3006054)}


def cmd_timing(db_dir, reps="25"):
    # The AER-4669 harness reads <state>_base / <state>_s1024; here those
    # are the dev and tol40 builds, so its "scaled - base" row is
    # "tol40 - dev".
    db_dir = Path(db_dir)
    for var, alias in (("dev", "base"), ("tol40", "s1024")):
        link = db_dir / f"tn_{alias}.sqlite"
        if not link.exists():
            link.symlink_to(f"tn_{var}.sqlite")
    m.TIMING = TIMING
    m.cmd_timing(db_dir, reps)


def cmd_rows(*dbs):
    for db in dbs:
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        for name, (la, lo) in LAKES.items():
            r = c.execute(
                "SELECT id, vertices, rings FROM water_polygons WHERE "
                "abs(min_lat - ?) < 0.002 AND abs(min_lon - ?) < 0.002 "
                "ORDER BY length(vertices) DESC LIMIT 1", (la, lo)).fetchone()
            v = np.frombuffer(r[1], "<f8").reshape(-1, 2)
            n = len(v)
            ends = (np.frombuffer(r[2], "<u2" if n <= 65535 else "<u4").tolist()
                    if r[2] else [n])
            start, per, lens = 0, 0.0, []
            for e in ends:
                ring = np.vstack([v[start:e], v[start:start + 1]])
                d = np.diff(ring, axis=0)
                per += np.hypot(d[:, 0] * 111.0, d[:, 1] * 111.0
                                * math.cos(math.radians(35.9))).sum()
                lens.append(e - start)
                start = e
            print(f"{Path(db).name} | {name} | {n} v | {len(ends)} rings | "
                  f"outer {lens[0]} | {per:.1f} km | {n / per:.2f} v/km")


if __name__ == "__main__":
    {"timing": cmd_timing, "rows": cmd_rows}[sys.argv[1]](*sys.argv[2:])
