# COMPOSE1 (AER-9371) diagnostic, a DDB_PATCH: 40 s after start, count every
# widget's paints for 10 s and write each painted widget's class, rectangle in
# its window and paints a second to $DDB_OUT.geom.json. Changes nothing drawn.
import json
import os

from PyQt6.QtCore import QEvent, QObject, QPoint, QTimer
from PyQt6.QtWidgets import QApplication

from pyefis import gui as _gui

_out = os.environ["DDB_OUT"] + ".geom.json"
_orig_init = _gui.initialize


class _Count(QObject):
    def __init__(self):
        super().__init__()
        self.n = {}

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Paint and obj.isWidgetType():
            self.n[obj] = self.n.get(obj, 0) + 1
        return False


def _initialize(*a, **k):
    r = _orig_init(*a, **k)
    c = _Count()

    def start():
        QApplication.instance().installEventFilter(c)
        QTimer.singleShot(10000, stop)

    def stop():
        QApplication.instance().removeEventFilter(c)
        rows = []
        for w, n in c.n.items():
            tl = w.mapTo(w.window(), QPoint(0, 0))
            rows.append({"class": type(w).__name__, "name": w.objectName(),
                         "parent": type(w.parentWidget()).__name__ if w.parentWidget() else None,
                         "window": w.window().windowTitle(),
                         "rect": [tl.x(), tl.y(), w.width(), w.height()], "paints_s": n / 10.0})
        rows.sort(key=lambda x: -x["rect"][2] * x["rect"][3])
        with open(_out, "w") as f:
            json.dump(rows, f, indent=1)

    _gui._compose1_geom = (c, start, stop)
    QTimer.singleShot(40000, start)
    return r


_gui.initialize = _initialize
