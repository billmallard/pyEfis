#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Time described-instrument art, uncached and cached (INS14).

docs/instrument_art_spec.md sections 7 and 8. For each file and span, the
median of ``--runs`` of:

- ``evaluate``: the whole display list, art included (what every paint cost
  before the cache);
- ``art paint``: the art ops alone painted straight into an image (section
  1's "uncached paint", and section 7's estimate at the caps);
- ``miss``: one widget frame after the cache is dropped (evaluate the art,
  draw its image, draw the frame): once per span change;
- ``hit``: one widget frame from the cache (evaluate the live parts, draw
  the image, paint the live ops): every frame.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. python tools/time_described_art.py \\
        conformance/instrument_description/valid/art_limits.yaml --span 480 800

The widget reads the FIX database through the in-memory test client, so no
gateway is needed. Prints one Markdown table row per file and span.
"""

import argparse
import statistics
import sys
import time
from pathlib import Path


def _median_ms(fn, runs):
    out = []
    for _ in range(runs):
        t = time.perf_counter()
        fn()
        out.append((time.perf_counter() - t) * 1000)
    return statistics.median(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--span", nargs="+", type=int, default=[480, 800])
    ap.add_argument("--runs", type=int, default=9)
    args = ap.parse_args(argv)

    import tests.mock_db.client
    import tests.mock_db.scheduler
    sys.modules["pyavtools.fix.client"] = tests.mock_db.client
    sys.modules["pyavtools.scheduler"] = tests.mock_db.scheduler
    import pyavtools.fix as fix
    from PyQt6.QtGui import QColor, QImage, QPainter
    from PyQt6.QtWidgets import QApplication, QWidget
    from pyefis.editor import instrument_description as idesc
    from pyefis.instruments.described import evaluate as ev
    from pyefis.instruments.described import paint
    from pyefis.instruments.described.widget import DescribedInstrument

    app = QApplication.instance() or QApplication(sys.argv[:1])
    fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})
    print("| File | Span | Art ops | Points | evaluate | art paint | miss | "
          "hit |")
    print("|---|---|---|---|---|---|---|---|")
    for path in args.files:
        doc, refusals = idesc.parse(path.read_bytes())
        if doc is None or refusals:
            sys.exit(f"{path}: {refusals}")
        for name, body in doc["inputs"].items():
            key = f"T{abs(hash((path, name))) % 10**8}"
            fix.db.define_item(key, name, "float", 0, 1000, "", 50000,
                               "Min,Max")
            fix.db.set_value(key, 500.0)
            item = fix.db.get_item(key)
            item.bad = item.fail = item.old = False
            opt = body["option"]
            doc["options"] = [dict(o, default=key) if o["name"] == opt else o
                              for o in doc.get("options") or []]
        points = sum(sum(1 for t in b["d"].split(" ") if t.isalpha()
                         and t != "Z") for el in doc.get("art", {}).get(
            "draw", []) for k, b in el.items() if k == "curve")
        for span in args.span:
            w = DescribedInstrument(None, doc)
            w.resize(span, span)
            img = QImage(span, span, QImage.Format.Format_ARGB32_Premultiplied)

            def frame():
                img.fill(QColor("#000000"))
                w.render(img, flags=QWidget.RenderFlag.DrawChildren)

            def miss():
                w._art = None
                frame()

            art = ev.evaluate_art(doc, w.options, (span, span),
                                  font_family=w.font_family)

            def art_paint():
                img.fill(QColor("#000000"))
                p = QPainter(img)
                paint.paint_ops(p, art)
                p.end()

            t_eval = _median_ms(lambda: ev.evaluate(
                doc, w.options, w.state, (span, span),
                font_family=w.font_family), args.runs)
            t_art = _median_ms(art_paint, args.runs)
            t_miss = _median_ms(miss, args.runs)
            frame()
            renders = w.art_renders
            t_hit = _median_ms(frame, args.runs)
            assert w.art_renders == renders, "a hit redrew the art"
            print(f"| {path.name} | {span} | {len(art)} | {points} | "
                  f"{t_eval:.1f} | {t_art:.1f} | {t_miss:.1f} | "
                  f"{t_hit:.2f} |", flush=True)
            w.deleteLater()
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
