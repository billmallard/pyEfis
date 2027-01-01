#!/usr/bin/env python3
"""Run pyEfis exactly as the `pyefis` entry point does, and count the paint
events each instrument receives (RND1a bench evidence: the round process's
frame rate).

    python paint_probe.py OUT.jsonl --config-file round_att.yaml -geometry ...

Every 10 s one JSON line goes to OUT.jsonl: the window's paint events per
second by widget class over that interval. A paint event is a frame that
widget actually drew; for the GL attitude it is one GL frame. Nothing else
about the process changes.
"""
import collections
import json
import sys
import time

from PyQt6.QtCore import QEvent, QObject, QTimer
from PyQt6.QtWidgets import QApplication

from pyefis import gui, main

OUT = sys.argv.pop(1)


class _Counter(QObject):
    def __init__(self):
        super().__init__()
        self.counts = collections.Counter()
        self.t0 = time.monotonic()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Paint:
            self.counts[type(obj).__name__] += 1
        return False

    def flush(self):
        now = time.monotonic()
        dt = now - self.t0
        rates = {k: round(v / dt, 2) for k, v in self.counts.most_common(12)}
        with open(OUT, "a") as f:
            f.write(json.dumps({"t": round(time.time(), 1), "s": round(dt, 1),
                                "paints_per_s": rates}) + "\n")
        self.counts.clear()
        self.t0 = now


_initialize = gui.initialize


def _probed_initialize(*args, **kwargs):
    _initialize(*args, **kwargs)
    counter = _Counter()
    QApplication.instance().installEventFilter(counter)
    timer = QTimer(QApplication.instance())
    timer.timeout.connect(counter.flush)
    timer.start(10000)
    gui._paint_probe = (counter, timer)


gui.initialize = _probed_initialize
sys.argv[0] = "pyefis"
main.main()
