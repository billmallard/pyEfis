#!/usr/bin/env python3
"""BRF26 (AER-8967) pictures: the moving map with every data layer on,
airways from NASR and from CIFP, plus a diff of the airway lines alone.

Per scene writes ``<scene>_nasr.png``, ``<scene>_cifp.png`` (the composed
offscreen map, 650x1040, north up) and ``<scene>_diff.png`` (the airways
layer alone on black: grey where both sources draw, red NASR only, green
CIFP only).

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. python3 \\
        docs/aer-8967-evidence/capture.py --out docs/aer-8967-evidence
"""
import argparse
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from tests.perf import measure as M

D = "/data/makerplane-data"
NAV = D + "/navaids/current/navaids.sqlite"
PROC = D + "/procedures/current/procedures.sqlite"
SCENES = {"los_angeles": (33.95, -118.0, 40.0),
          "raleigh": (35.8, -78.8, 40.0),
          "kansas_80nm": (37.5, -97.5, 80.0)}
W, H = 650, 1040


def compose(bench, app, arm, lat, lon, range_nm):
    from PyQt6.QtCore import QPoint
    from PyQt6.QtGui import QImage, QPainter, QRegion
    from PyQt6.QtWidgets import QWidget
    args = bench._parse_args([
        "--w", str(W), "--h", str(H), "--lat", str(lat), "--lon", str(lon),
        "--tile-path", D + "/terrain/tiles",
        "--water-db", D + "/water/current/water.sqlite",
        "--water-max-vertices", "1024",
        "--highway-db", D + "/highways/current/highways.sqlite",
        "--nasr-db", D + "/navdata/current/airports.sqlite",
        "--navaid-db", NAV])
    bench._bootstrap_fix_db(lat, lon, 0.0, 3000.0)
    w = bench.build_widget(args)
    w.orientation = "north_up"
    w.range_nm = range_nm
    w.layer_airways = True
    w.layer_airspace = True
    w.airspace_db_path = D + "/airspace/current/airspace.sqlite"
    if arm == "cifp":
        w.procedures_db_path = PROC
    w.show()
    w._build_layers()
    bench._pump(app, 0.3)
    M._await_publish(bench, app, w)
    bench._pump(app, 4.0)               # let every collector land
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(0)
    p = QPainter(img)
    w.render(p, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
    p.end()
    w.hide()
    app.processEvents()
    return img


def airways_only(arm, lat, lon, range_nm):
    from PyQt6.QtGui import QImage, QPainter
    from pyefis.instruments import map as moving_map
    from pyefis.instruments.map.layers.navaids import AirwaysLayer
    opts = dict(perf=None, navaid_db_path=NAV)
    if arm == "cifp":
        opts["procedures_db_path"] = PROC
    lay = AirwaysLayer()
    lay.configure(SimpleNamespace(**opts))
    x = moving_map.MapTransform(lat, lon, range_nm, 0.0, W, H, 0.5)
    x.defer_render = True
    lay._label_max_nm = 0.0             # lines only
    lay._snap = (lay._key(x), lay._work((None, lat, lon, range_nm)))
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(0)
    p = QPainter(img)
    lay.paint(p, x)
    p.end()
    buf = img.constBits()
    buf.setsize(img.sizeInBytes())
    px = np.frombuffer(buf, np.uint32).reshape(H, img.bytesPerLine() // 4)[:, :W]
    return (px & 0xFFFFFF) != 0


def diff_image(a, b, path):
    from PyQt6.QtGui import QImage
    rgb = np.zeros((H, W, 4), np.uint8)
    rgb[..., 3] = 255
    both, a_only, b_only = a & b, a & ~b, b & ~a
    rgb[both] = (110, 110, 110, 255)
    rgb[a_only] = (60, 60, 255, 255)      # BGRA: red
    rgb[b_only] = (60, 220, 60, 255)      # green
    img = QImage(rgb.tobytes(), W, H, W * 4, QImage.Format.Format_ARGB32)
    img.save(str(path))
    return int(a_only.sum()), int(b_only.sum()), int(both.sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=".")
    ap.add_argument("--scenes", default=",".join(SCENES))
    a = ap.parse_args()
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    bench = M.load_bench()
    out = Path(a.out)
    for scene in a.scenes.split(","):
        lat, lon, rng = SCENES[scene]
        for arm in ("nasr", "cifp"):
            compose(bench, app, arm, lat, lon, rng).save(
                str(out / ("%s_%s.png" % (scene, arm))))
        counts = diff_image(airways_only("nasr", lat, lon, rng),
                            airways_only("cifp", lat, lon, rng),
                            out / ("%s_diff.png" % scene))
        print(scene, "px nasr-only=%d cifp-only=%d both=%d" % counts)


if __name__ == "__main__":
    main()
