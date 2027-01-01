#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Valid descriptions whose drawing cost the B5 limits do not bound (INS14
evidence, AER-8435; see README.md). The version 1 case predates art.

Each case is valid/minimal.yaml plus one change, checked by the validator,
then drawn by the device widget offscreen: the first frame (the art cache
miss) and a later frame (the hit).

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. python docs/images/ins14/stress.py --span 480
"""

import argparse
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def across(n, side=100):
    """n points, every segment crossing the canvas."""
    return " ".join(["M 0 0"] + [f"L {(i % 2) * side} {(i * 7) % side}"
                                 for i in range(1, n)])


def stops16():
    return "[" + ", ".join(f'[{i / 15:.4g}, "#{16 * i:02x}{16 * i:02x}'
                           f'{16 * i:02x}80"]' for i in range(16)) + "]"


CASES = {
    "art: one 4096-point curve, width 100, crossing the canvas":
        "\nart:\n  draw:\n    - curve: {d: \"%s\", stroke: \"#c0c0c0\", "
        "width: 100}\n" % across(4096),
    "art: 1024 canvas-sized circles, translucent radial gradient":
        "\nart:\n  gradients:\n    g: {radial: [50, 50, 50], stops: %s}\n"
        "  draw:\n" % stops16()
        + "    - circle: {cx: 50, cy: 50, r: 50, fill: gradient.g}\n" * 1024,
    "draw, version 1 only: 16 polylines of 64 points, width 100":
        "DRAW" + "  - polyline: {points: [%s], stroke: \"#c0c0c0\", "
        "width: 100}\n" % ", ".join(
            f"[{(i % 2) * 100}, {(i * 7) % 100}]" for i in range(64)) * 16,
    "draw: one 1024-point curve, width 1, crossing the canvas":
        "DRAW  - curve: {d: \"%s\", stroke: \"#c0c0c0\"}\n" % across(1024),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--span", type=int, nargs="+", default=[480])
    args = ap.parse_args()
    import tests.mock_db.client
    import tests.mock_db.scheduler
    sys.modules["pyavtools.fix.client"] = tests.mock_db.client
    sys.modules["pyavtools.scheduler"] = tests.mock_db.scheduler
    import pyavtools.fix as fix
    from PyQt6.QtGui import QColor, QImage
    from PyQt6.QtWidgets import QApplication, QWidget
    from pyefis.editor import instrument_description as idesc
    from pyefis.instruments.described.widget import DescribedInstrument
    app = QApplication.instance() or QApplication(sys.argv[:1])
    fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})
    fix.db.define_item("OILP1", "oil", "float", 0, 100, "", 50000, "Min,Max")
    fix.db.set_value("OILP1", 50.0)
    item = fix.db.get_item("OILP1")
    item.bad = item.fail = item.old = False
    base = (ROOT / "conformance/instrument_description/valid/minimal.yaml"
            ).read_text().split("\n", 3)[3]
    print("| Case | Span | Bytes | Valid | First frame (miss) | Later frame "
          "(hit) |")
    print("|---|---|---|---|---|---|")
    for name, extra in CASES.items():
        if extra.startswith("DRAW"):
            assert "\ndraw:\n" in base
            text = base.replace("\ndraw:\n", "\ndraw:\n" + extra[4:], 1)
        else:
            text = base + extra
        doc, refusals = idesc.parse(text.encode())
        if doc is not None:
            refusals += idesc.validate(doc, shipped_types=frozenset())
        for span in args.span:
            if refusals:
                print(f"| {name} | {span} | {len(text)} | refused: "
                      f"{refusals[0]} | | |")
                continue
            w = DescribedInstrument(None, doc)
            w.resize(span, span)
            img = QImage(span, span, QImage.Format.Format_ARGB32_Premultiplied)

            def frame():
                img.fill(QColor("#000000"))
                t = time.perf_counter()
                w.render(img, flags=QWidget.RenderFlag.DrawChildren)
                return (time.perf_counter() - t) * 1000
            miss = frame()
            hit = statistics.median(frame() for _ in range(3))
            print(f"| {name} | {span} | {len(text)} | yes | {miss:.0f} ms | "
                  f"{hit:.0f} ms |", flush=True)
            w.deleteLater()
    del app


if __name__ == "__main__":
    main()
