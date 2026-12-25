#!/usr/bin/env python3
"""BRF26 (AER-8967): the airways layer's own paint and collect cost, NASR
vs CIFP, with nothing else on the map. Raleigh, 40 NM, 650x1040, the
bench's installed packs; each arm paints the same transform 300 times into
an ARGB image, interleaved so a load change hits both arms.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. python3 \\
        docs/aer-8967-evidence/airways_paint_only.py
"""
import json
import statistics
import time
from types import SimpleNamespace

from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtWidgets import QApplication

from pyefis.instruments import map as moving_map
from pyefis.instruments.map.layers.navaids import AirwaysLayer

D = "/data/makerplane-data"
LAT, LON, RANGE, W, H = 35.8, -78.8, 40.0, 650, 1040


def layer(arm):
    opts = dict(perf=None, navaid_db_path=D + "/navaids/current/navaids.sqlite")
    if arm == "cifp":
        opts["procedures_db_path"] = D + "/procedures/current/procedures.sqlite"
    lay = AirwaysLayer()
    lay.configure(SimpleNamespace(**opts))
    return lay


def main():
    app = QApplication.instance() or QApplication([])  # noqa: F841
    x = moving_map.MapTransform(LAT, LON, RANGE, 0.0, W, H, 0.5)
    x.defer_render = True
    lays, collect_ms = {}, {}
    for arm in ("nasr", "cifp"):
        lay = layer(arm)
        t0 = time.perf_counter()
        rows = lay._work((None, LAT, LON, RANGE))     # first: CIFP builds
        first = (time.perf_counter() - t0) * 1e3
        t0 = time.perf_counter()
        for _ in range(20):
            lay._work((None, LAT, LON, RANGE))
        collect_ms[arm] = dict(first_ms=round(first, 2), warm_ms=round(
            (time.perf_counter() - t0) * 1e3 / 20, 3), segments=len(rows))
        lay._snap = (lay._key(x), rows)
        lays[arm] = lay
    img = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    paint = {"nasr": [], "cifp": []}
    for _ in range(300):
        for arm, lay in lays.items():
            img.fill(0)
            p = QPainter(img)
            t0 = time.perf_counter()
            lay.paint(p, x)
            paint[arm].append((time.perf_counter() - t0) * 1e3)
            p.end()
    out = {}
    for arm, v in paint.items():
        v.sort()
        out[arm] = dict(collect_ms[arm], paint_median_ms=round(
            statistics.median(v), 3), paint_p95_ms=round(v[int(0.95 * len(v))], 3))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
