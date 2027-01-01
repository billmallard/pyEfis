#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Time described instruments through the widget with the static cache
(INS20 evidence; see README.md). For each file, span and quality state
(live, then failed), the median of RUNS of:

- ``uncached``: the whole display list evaluated and painted, as every frame
  cost before INS20 (the art from its image, as INS14 left it);
- ``hit``: one widget frame from the caches: evaluate the value-bound run,
  draw the art and static images and the run's ops (every frame);
- ``rebuild``: one widget frame after the static cache is dropped: evaluate
  and draw the static images too (once per cache key: a span, option, theme,
  limit, annunciate or quality change).

Each file's inputs read a key whose range is 0 to 100000, the worst case for
ticks and labels on aux.Min/aux.Max (128 marks). Prints one JSON line per row.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. python3 docs/images/ins20/time_split.py FILE...
"""
import json
import statistics
import sys
import time
from pathlib import Path

import tests.mock_db.client
import tests.mock_db.scheduler
sys.modules["pyavtools.fix.client"] = tests.mock_db.client
sys.modules["pyavtools.scheduler"] = tests.mock_db.scheduler
import pyavtools.fix as fix  # noqa: E402
from PyQt6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402
from pyefis.editor import instrument_description as idesc  # noqa: E402
from pyefis.instruments.described import paint  # noqa: E402
from pyefis.instruments.described.widget import DescribedInstrument  # noqa: E402

RUNS = 7
SPANS = (480, 800)


def median_ms(fn):
    out = []
    for _ in range(RUNS):
        t = time.perf_counter()
        fn()
        out.append((time.perf_counter() - t) * 1000)
    return round(statistics.median(out), 2)


def main(files):
    app = QApplication.instance() or QApplication(sys.argv[:1])
    fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})
    for path in map(Path, files):
        doc, refusals = idesc.parse(path.read_bytes())
        refusals += idesc.validate(doc, shipped_types=frozenset())
        cost = idesc.drawing_cost(doc)
        keys = []
        for name, body in doc["inputs"].items():
            key = f"T{len(keys)}{abs(hash((str(path), name))) % 10**8}"
            fix.db.define_item(key, name, "float", 0, 100000, "", 50000,
                               "Min,Max,lowAlarm,lowWarn,highWarn,highAlarm")
            item = fix.db.get_item(key)
            for aux, v in (("Min", 0), ("Max", 100000), ("lowAlarm", 20000),
                           ("lowWarn", 40000), ("highWarn", 60000),
                           ("highAlarm", 80000)):
                item.set_aux_value(aux, v)
            fix.db.set_value(key, 50000.0)
            item.bad = item.fail = item.old = False
            keys.append(item)
            doc["options"] = [dict(o, default=key) if o["name"] == body["option"]
                              else o for o in doc.get("options") or []]
        for lost in (False, True):
            if lost and not doc.get("on_fail"):
                continue
            for span in SPANS:
                w = DescribedInstrument(None, doc)
                w.resize(span, span)
                for item in keys:
                    item.fail = lost
                img = QImage(span, span, QImage.Format.Format_ARGB32_Premultiplied)
                value = [50000.0]

                def frame():
                    # A new value each frame, as in flight.
                    value[0] = 50000.0 + (value[0] + 7) % 1000
                    for item in keys:
                        item.value = value[0]
                    img.fill(QColor("#000000"))
                    w.render(img, flags=QWidget.RenderFlag.DrawChildren)

                def rebuild():
                    w._static = None
                    frame()

                def uncached():
                    dl = w.display_list()
                    img.fill(QColor("#000000"))
                    p = QPainter(img)
                    art = w._art_image()
                    if art is not None:
                        p.drawImage(0, 0, art)
                    paint.paint_ops(p, dl["ops"][len(w._art.ops):])
                    p.end()

                frame()
                renders = w.static_renders
                row = {"file": path.name, "span": span, "lost": lost,
                       "cost": cost, "valid": not refusals,
                       "uncached_ms": median_ms(uncached),
                       "hit_ms": median_ms(frame)}
                assert w.static_renders == renders, "a hit redrew the static images"
                row["rebuild_ms"] = median_ms(rebuild)
                print(json.dumps(row), flush=True)
                w.deleteLater()
    del app


if __name__ == "__main__":
    main(sys.argv[1:])
