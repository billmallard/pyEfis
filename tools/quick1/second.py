#  SPDX-License-Identifier: GPL-2.0-or-later
"""QUICK1 (AER-9542, pyEfis#1180): the second display as a Qt Quick window.

``build()`` takes a screen the screen builder has already built (the six-pack)
and shows its HSI and airspeed dial in a ``QQuickView`` with Qt's threaded
render loop. The screen itself is never shown: its instruments stay the
controllers (views.py), laid out once so each has its geometry, then hidden,
so none of them paints.

FIX values drain in this window's own frame, in Qt Quick's polish pass, not
on FIXCOAL1's fallback timer (TRIGGER, below; the default is "polish"):

- a float arriving from the FIX client marks the coalescer as before; the
  first mark after a frame also posts one wake to this window. Quality flags,
  aux data and bool, int and str values, which reach the controllers past
  the coalescer, post the same wake;
- the wake polishes an empty item of ours, which asks Qt Quick for a frame;
- in that frame Qt's polish pass, on the GUI thread, calls the item's
  updatePolish: the coalescer drains (``drain(clock=True)``, so its fallback
  timer stands back as it does for the attitude indicator's clock), the
  controllers' slots run, and each view sets the properties that changed.
  The pass goes on to polish the items those properties dirtied;
- then the render thread syncs the items (the GUI thread waits) and draws.

``beforeSynchronizing``, which the backlog item names, is emitted on the
render thread with the GUI thread blocked: a drain there would run every
FIX slot (Python) on the render thread, and QML properties belong to the GUI
thread. The polish pass is the last GUI-thread step before that sync.
``afterAnimating`` was measured and dropped: it comes after the polish pass,
so every data frame brought a second frame (docs/perf/quick1/design.md).

Used by tools/dual_display_bench.py (``DDB_SECOND_VIEW=quick``) and by
tools/quick1/capture.py.
"""

import os
import tempfile
import threading
import time

from PyQt6.QtCore import (QCoreApplication, QEvent, QObject, QPoint, QTimer, QUrl, Qt,
                          pyqtSlot)

from . import views

_WAKE = QEvent.Type(QEvent.registerEventType())

#: Where the drain runs. "afteranimating": QQuickWindow.afterAnimating, a wake
#: asks for a frame with update(). "frameanimation": a QML FrameAnimation's
#: tick, which Qt's animation driver gives inside the window's frame before it
#: polishes; a wake starts it and its tick stops it. Both run on the GUI thread
#: in the window's own frame (QUICK1_TRIGGER).
#: "polish": the updatePolish of an item of our own, polished by a wake: Qt
#: runs it in its polish pass, the step right before sync, and keeps polishing
#: what it dirties (the Text and Shape items) in the same pass.
TRIGGER = os.environ.get("QUICK1_TRIGGER", "polish")

#: The instruments QUICK1 moves, by controller class: (view key, QML file).
MOVED = ("HSI", "Airspeed")


def controllers(screen_widget, classes=MOVED):
    """{class name: (controller, QRect in the screen)} for the first instance
    of each class in a built screen."""
    from PyQt6.QtWidgets import QWidget
    out = {}
    for w in screen_widget.findChildren(QWidget):
        name = type(w).__name__
        if name in classes and name not in out:
            tl = w.mapTo(screen_widget, QPoint(0, 0))
            out[name] = (w, (tl.x(), tl.y(), w.width(), w.height()))
    return out


def lay_out_hidden(screen_widget, width, height):
    """Give a built screen its size and lay it out without showing it: shown
    off screen once (resize and show events reach every instrument, which
    builds the HSI's scene), then hidden, so no instrument paints."""
    screen_widget.setParent(None)
    screen_widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    screen_widget.resize(width, height)
    screen_widget.show()
    QCoreApplication.processEvents()
    screen_widget.hide()


def root_qml(path, size, placed):
    """Write the window's root QML: a black field holding one view per moved
    instrument at the controller's own geometry."""
    parts = []
    for i, (name, (x, y, w, h)) in enumerate(placed):
        comp = views.VIEWS[name][1][:-4]
        parts.append("    %s { objectName: 'view%d'; x: %d; y: %d; w: %d; h: %d }"
                     % (comp, i, x, y, w, h))
    # q1clock: the window's own frame tick, started by a wake and stopped by
    # the tick it gives (TRIGGER "frameanimation", below).
    parts.append("    FrameAnimation { objectName: 'q1clock'; running: false }")
    qml = ("import QtQuick\nimport 'file://%s'\n"
           "Rectangle {\n    color: 'black'; width: %d; height: %d\n%s\n}\n"
           % (views.QML_DIR, size[0], size[1], "\n".join(parts)))
    with open(path, "w") as f:
        f.write(qml)


def _polisher_class():
    from PyQt6.QtQuick import QQuickItem

    class Polisher(QQuickItem):
        """An empty item whose polish is the frame's drain point."""

        def __init__(self, fn):
            super().__init__()
            self._fn = fn

        def updatePolish(self):
            self._fn()
    return Polisher


def _Polisher(fn):
    return _polisher_class()(fn)


class QuickSecond(QObject):
    """The window, its views and the frame-synced drain."""

    def __init__(self, screen_widget, size, title="DDB-SECOND", st=None, section=None,
                 window_name="SECOND", tmp=None):
        super().__init__()
        # Greyscale text, as the widgets' raster engine draws it: Qt Quick's
        # distance-field text otherwise uses subpixel (LCD) antialiasing on the
        # Pi, with coloured fringes on every numeral. Read when the scene
        # graph starts, so it must be set before the first window.
        os.environ.setdefault("QSG_DISTANCEFIELD_ANTIALIASING", "gray")
        from PyQt6.QtQuick import QQuickView
        self.st = st
        self.wn = window_name
        self._section = section
        self.tmp = tmp or tempfile.mkdtemp(prefix="quick1-")
        lay_out_hidden(screen_widget, size[0], size[1])
        found = controllers(screen_widget)
        self.missing = [n for n in MOVED if n not in found]
        placed = [(n, found[n][1]) for n in MOVED if n in found]
        path = os.path.join(self.tmp, "second.qml")
        root_qml(path, size, placed)
        v = self.view = QQuickView()
        v.setTitle(title)
        v.setColor(Qt.GlobalColor.black)
        v.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        v.setSource(QUrl.fromLocalFile(path))
        if v.status() != QQuickView.Status.Ready:
            raise RuntimeError("QUICK1 QML errors: %s" % [e.toString() for e in v.errors()])
        v.resize(size[0], size[1])
        root = v.rootObject()
        self.views = []
        for i, (name, _rect) in enumerate(placed):
            cls = views.VIEWS[name][0]
            item = root.findChild(QObject, "view%d" % i)
            vw = cls(found[name][0], item, views._Images(self.tmp, name))
            vw.name = name
            if section is not None:
                vw.sync = section("quick:view " + name, vw.sync)
            self.views.append(vw)
        self._lock = threading.Lock()
        self._requested = False
        self._fresh = False
        self.frames = 0          # presented frames that carried new state
        self.swaps = 0           # every presented frame
        self.wakes = 0
        self.started = 0         # frames whose start ran the drain
        self.skipped = 0         # frame starts no FIX change asked for
        self._hooked = set()
        self._asked_at = None
        self.latency_ms = []     # first FIX change -> the frame's drain
        self.wake_ms = []        # first FIX change -> the wake handled
        self._coalescer = None
        frame = self._frame if section is None else section("quick:frame", self._frame)
        self._frame_cb = frame
        self._clock = root.findChild(QObject, "q1clock")
        self._polisher = None
        if TRIGGER == "frameanimation":
            self._clock.triggered.connect(frame)
        elif TRIGGER == "polish":
            self._polisher = _Polisher(frame)
            self._polisher.setParentItem(v.contentItem())
        else:
            v.afterAnimating.connect(frame)
        v.frameSwapped.connect(self._swapped, Qt.ConnectionType.QueuedConnection)
        QTimer.singleShot(0, self._hook)
        for vw in self.views:
            vw.sync()

    # -- the FIX side --------------------------------------------------------
    def _hook(self):
        """Hook the coalescer once it exists (main.py installs it after the
        screens are built). Wraps this coalescer instance's mark only."""
        from pyefis import fix_coalesce
        c = fix_coalesce.coalescer
        if c is None:
            QTimer.singleShot(100, self._hook)
            return
        if self._coalescer is c:
            return
        self._coalescer = c
        orig = c.mark

        def mark(item, seen):
            orig(item, seen)
            self._poke()
        c.mark = mark
        self._hook_items()
        self.view.update()

    def _hook_items(self):
        """What reaches a controller without the coalescer also asks for a
        frame: every key's quality flags and aux data, and the values of
        bool, int and str keys, all emitted per message (FIXCOAL1). Without
        this a failure flag on a quiet bus would never reach the view. Float
        values are left to the coalescer's mark: a drain emits them inside the
        frame, where a wake would only ask for a second, empty frame."""
        import pyavtools.fix as fix
        items = getattr(fix.db, "_Database__items", {})
        direct = Qt.ConnectionType.DirectConnection
        for it in list(items.values()):
            if id(it) in self._hooked:
                continue
            self._hooked.add(id(it))
            for sig in (it.oldChanged, it.badChanged, it.failChanged, it.annunciateChanged,
                        it.auxChanged):
                sig.connect(self._poke, direct)
            if it.dtype in (bool, int, str):
                it.valueChanged[it.dtype].connect(self._poke, direct)

    def _poke(self, *_args):
        """Any thread: ask for one frame, unless one is already asked for."""
        with self._lock:
            if self._requested:
                return
            self._requested = True
            self._asked_at = time.monotonic()
        QCoreApplication.postEvent(self, QEvent(_WAKE))

    def event(self, ev):
        if ev.type() == _WAKE:
            self.wakes += 1
            if self._asked_at is not None:
                self.wake_ms.append((time.monotonic() - self._asked_at) * 1000.0)
            if TRIGGER == "frameanimation":
                self._clock.setProperty("running", True)
            elif TRIGGER == "polish":
                self._polisher.polish()
            else:
                self.view.update()
            return True
        return super().event(ev)

    # -- the frame -------------------------------------------------------------
    def _frame(self):
        """The frame's start, GUI thread (TRIGGER): drain, then push what
        changed."""
        t0 = time.perf_counter_ns()
        self.started += 1
        if TRIGGER == "frameanimation":
            self._clock.setProperty("running", False)
        with self._lock:
            asked, self._requested = self._requested, False
            at = self._asked_at
        if asked and at is not None:
            self.latency_ms.append((time.monotonic() - at) * 1000.0)
        if not asked and self._coalescer is not None:
            # A frame no FIX change asked for (Qt Quick presents one after
            # each data frame, cause not traced): nothing to read.
            self.skipped += 1
            return
        c = self._coalescer
        if c is not None:
            c.drain(clock=True)
        changed = False
        for vw in self.views:
            if vw.sync():
                changed = True
                if self.st is not None:
                    self.st["paints"][self.wn][vw.name] += 1
                    self.st["inst"][self.wn][(vw.name, id(vw))] += 1
        if changed:
            self._fresh = True
        if self.st is not None:
            self.st["frame_ns"][self.wn] += time.perf_counter_ns() - t0
            self.st["paint_ns"][self.wn] += 0

    @pyqtSlot()
    def _swapped(self):
        self.swaps += 1
        if self._fresh:
            self._fresh = False
            self.frames += 1
            if self.st is not None:
                self.st["frames"][self.wn] += 1


def build(screen_widget, size, **kw):
    return QuickSecond(screen_widget, size, **kw)
