#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Time described-instrument files layer by layer (INS19 evidence; see
README.md): the art ops once (uncached) and draw plus on_fail (every frame),
at the worst-case key range, failed and not, at 480 and 800 px.

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src:. python3 docs/images/ins19/time_cap.py FILE...
"""
import json, statistics, sys, time
from pathlib import Path
import tests.mock_db.client, tests.mock_db.scheduler
sys.modules["pyavtools.fix.client"] = tests.mock_db.client
sys.modules["pyavtools.scheduler"] = tests.mock_db.scheduler
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import QApplication
from pyefis.editor import instrument_description as idesc
from pyefis.instruments.described import evaluate as ev, paint
app = QApplication.instance() or QApplication(sys.argv[:1])
spans = [480, 800]
AUX = {"Min": 0, "Max": 100000, "lowAlarm": 20000, "lowWarn": 40000, "highWarn": 60000, "highAlarm": 80000}
for f in sys.argv[1:]:
    doc, ref = idesc.parse(Path(f).read_bytes())
    ref += idesc.validate(doc, shipped_types=frozenset())
    c = idesc.drawing_cost(doc)
    for lost in (False, True):
        state = {n: {"value": 50.0, "old": False, "bad": False, "fail": lost, "annunciate": False, "aux": AUX} for n in doc["inputs"]}
        for span in spans:
            dl = ev.evaluate(doc, {}, state, (span, span))
            art = [o for o in dl["ops"] if next(iter(o.values()))["from"].startswith("art")]
            frame = [o for o in dl["ops"] if not next(iter(o.values()))["from"].startswith("art")]
            if lost and not doc.get("on_fail"):
                continue
            img = QImage(span, span, QImage.Format.Format_ARGB32_Premultiplied)
            res = {"file": Path(f).name, "span": span, "lost": lost, "cost": c, "valid": not ref}
            for key, ops in (("art_ms", art), ("frame_ms", frame)):
                ts = []
                for _ in range(5):
                    img.fill(QColor("#000000")); p = QPainter(img); t = time.perf_counter()
                    paint.paint_ops(p, ops); p.end(); ts.append((time.perf_counter() - t) * 1000)
                res[key] = round(statistics.median(ts), 1)
            print(json.dumps(res), flush=True)
