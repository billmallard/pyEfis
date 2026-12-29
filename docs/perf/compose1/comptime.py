# COMPOSE1 (AER-9371) diagnostic, a DDB_PATCH: time every compose of the main
# window (QOpenGLWidget aboutToCompose -> frameSwapped, wall and thread CPU)
# and pair it with the region Qt logs inside that compose
# (qt.qpa.backingstore "Composing and flushing <region>"). From 40 s after
# start for 60 s; one JSON line per compose in $DDB_OUT.comptime.jsonl.
# Changes nothing drawn.
import json
import os
import time

from PyQt6.QtCore import QLoggingCategory, QTimer, qInstallMessageHandler
from PyQt6.QtOpenGLWidgets import QOpenGLWidget

from pyefis import gui as _gui

_out = os.environ["DDB_OUT"] + ".comptime.jsonl"
_orig_init = _gui.initialize
_rows = []
_cur = {}
_on = [False]
_prefix = "Composing and flushing "


def _handler(mode, ctx, msg):
    if msg.startswith(_prefix):
        if _on[0] and "t0" in _cur:
            _cur["region"] = msg[len(_prefix):msg.index(" of QWidgetWindow")]
        return
    print(msg, flush=True)


def _initialize(*a, **k):
    r = _orig_init(*a, **k)
    QLoggingCategory.setFilterRules("qt.qpa.backingstore.debug=true")
    qInstallMessageHandler(_handler)

    def about():
        if _on[0] and "t0" not in _cur:
            _cur["t0"] = time.perf_counter_ns()
            _cur["c0"] = time.thread_time_ns()

    def swapped():
        if "t0" in _cur:
            _rows.append({"ms": (time.perf_counter_ns() - _cur["t0"]) / 1e6,
                          "cpu_ms": (time.thread_time_ns() - _cur["c0"]) / 1e6,
                          "region": _cur.get("region")})
            _cur.clear()

    def hook():
        for w in _gui.mainWindow.findChildren(QOpenGLWidget):
            w.aboutToCompose.connect(about)
            w.frameSwapped.connect(swapped)
        _on[0] = True
        QTimer.singleShot(60000, dump)

    def dump():
        _on[0] = False
        with open(_out, "w") as f:
            for row in _rows:
                f.write(json.dumps(row) + "\n")

    QTimer.singleShot(40000, hook)
    return r


_gui.initialize = _initialize
