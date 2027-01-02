#  SPDX-License-Identifier: GPL-2.0-or-later
"""QUICK2 (AER-9674, pyEfis#1181): a Qt Quick instrument inside the MAIN window.

A spike, not shipped code. QUICK1 (tools/quick1) showed a whole second window
in Qt Quick. The main window holds the attitude indicator (a QOpenGLWidget
with the SVS), the map, the tab pages and the overlays (SystemMenu, the
keypads), so a Qt Quick instrument there has to share the window with
widgets. This puts the main screen's HSI into Qt Quick two ways:

- ``quickwidget``: a ``QQuickWidget`` at the HSI's place, a child of the same
  screen widget. Qt Quick renders it on the GUI thread into a texture, and the
  window composes that texture with the QOpenGLWidget's and the raster
  widgets' in one flush. ``quickwidget-top`` adds ``WA_AlwaysStackOnTop``,
  which Qt documents as the way to blend a QQuickWidget over what is under it
  (and which puts it over every widget, overlays included).
- ``container``: a ``QQuickView`` (threaded render loop, its own render
  thread) inside ``QWidget.createWindowContainer``, a native child window at
  the HSI's place.

Plus ``hide``, the control: the HSI hidden and nothing drawn in its place,
the floor either way could reach.

The third way, the whole main window in Qt Quick, is not built: it needs the
attitude indicator, the SVS, the map, the tab pages and every overlay in Qt
Quick first (docs/perf/quick2/README.md).

The controller is today's HSI, built by the screen builder from the YAML, left
in its place in the screen and hidden, so it keeps its geometry (touch and
``edit_focus`` hit tests map through it) and does not paint. The view is
QUICK1's ``HsiView`` unchanged. It syncs right after each FIX drain (the
attitude indicator's frame tick, FIXCOAL1), on flag and non-float changes,
which pass the coalescer, and after any input it forwards to the controller.
"""

import os
import tempfile
import threading

from PyQt6.QtCore import QCoreApplication, QEvent, QObject, QPoint, QPointF, QUrl, Qt
from PyQt6.QtGui import QMouseEvent

try:
    from tools.quick1 import views
except ImportError:  # tests/tools shadows tools/ under pytest (tests/tools/test_quick2.py)
    from quick1 import views

_SYNC = QEvent.Type(QEvent.registerEventType())

MODES = ("quickwidget", "quickwidget-top", "container", "hide")

#: Mouse events a view forwards to its controller (touch arrives as these:
#: the HSI takes no touch events of its own).
_FORWARD = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease,
            QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseMove)


def find_controllers(root, classes=("HSI",)):
    """Every visible instance of *classes* under *root* (the main window's
    shown screen), as a list."""
    from PyQt6.QtWidgets import QWidget
    return [w for w in root.findChildren(QWidget)
            if type(w).__name__ in classes and w.isVisible()]


def _root_qml(path, comp, w, h):
    qml = ("import QtQuick\nimport 'file://%s'\n"
           "Item {\n    width: %d; height: %d\n"
           "    %s { objectName: 'view0'; x: 0; y: 0; w: %d; h: %d }\n}\n"
           % (views.QML_DIR, w, h, comp, w, h))
    with open(path, "w") as f:
        f.write(qml)


def _forwarder_class():
    from PyQt6.QtWidgets import QApplication

    class Forwarder(QObject):
        """Event filter on the Qt Quick surface: mouse events go to the hidden
        controller, in its own coordinates (the surface sits exactly over
        it), so the controller's touch rules and its ``edit_focus`` claim run
        unchanged. Nothing reaches the QML items: they take no input."""

        def __init__(self, ctrl, after):
            super().__init__()
            self.ctrl = ctrl
            self.after = after
            self.forwarded = 0

        def eventFilter(self, obj, ev):
            if ev.type() in _FORWARD:
                self.forwarded += 1
                # A scroll area (the HSI is a QGraphicsView) takes its mouse
                # events at its viewport, in the viewport's coordinates.
                tgt = self.ctrl
                vp = getattr(tgt, "viewport", None)
                if callable(vp):
                    tgt = vp()
                pos = QPointF(tgt.mapFrom(self.ctrl, QPoint(0, 0))) + ev.position()
                fwd = QMouseEvent(ev.type(), pos, ev.scenePosition(), ev.globalPosition(),
                                  ev.button(), ev.buttons(), ev.modifiers(), ev.pointingDevice())
                QApplication.sendEvent(tgt, fwd)
                self.after()
                return True
            return False
    return Forwarder


class MainQuick(QObject):
    """One moved instrument: its controller, its view and its surface."""

    def __init__(self, ctrl, mode, st=None, section=None, tmp=None):
        super().__init__()
        if mode not in MODES:
            raise ValueError("QUICK2 mode %r, not one of %s" % (mode, MODES))
        os.environ.setdefault("QSG_DISTANCEFIELD_ANTIALIASING", "gray")
        self.ctrl = ctrl
        self.mode = mode
        self.st = st
        self.name = type(ctrl).__name__
        self.tmp = tmp or tempfile.mkdtemp(prefix="quick2-")
        self.win = ctrl.window().objectName() or type(ctrl.window()).__name__
        parent = ctrl.parentWidget()
        g = ctrl.geometry()
        self.geom = (g.x(), g.y(), g.width(), g.height())
        self.syncs = 0
        self.changes = 0
        self.frames = 0      # container only: frames its window presented
        self._lock = threading.Lock()
        self._requested = False
        self._coalescer = None
        self._hooked = set()
        self.surface = self.window = None
        self.view = None
        ctrl.hide()
        if mode == "hide":
            return
        path = os.path.join(self.tmp, "main-%s.qml" % self.name)
        _root_qml(path, views.VIEWS[self.name][1][:-4], g.width(), g.height())
        if mode.startswith("quickwidget"):
            from PyQt6.QtQuickWidgets import QQuickWidget
            s = QQuickWidget(parent)
            s.setObjectName("quick2-" + self.name)
            s.setClearColor(Qt.GlobalColor.transparent)
            s.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            if mode == "quickwidget-top":
                s.setAttribute(Qt.WidgetAttribute.WA_AlwaysStackOnTop, True)
            s.setResizeMode(QQuickWidget.ResizeMode.SizeRootObjectToView)
            s.setSource(QUrl.fromLocalFile(path))
            if s.status() != QQuickWidget.Status.Ready:
                raise RuntimeError("QUICK2 QML errors: %s" % [e.toString() for e in s.errors()])
            root = s.rootObject()
            self.surface = s
            target = s
        else:
            from PyQt6.QtQuick import QQuickView
            from PyQt6.QtWidgets import QWidget
            v = QQuickView()
            v.setColor(Qt.GlobalColor.transparent)
            v.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
            v.setSource(QUrl.fromLocalFile(path))
            if v.status() != QQuickView.Status.Ready:
                raise RuntimeError("QUICK2 QML errors: %s" % [e.toString() for e in v.errors()])
            root = v.rootObject()
            v.frameSwapped.connect(self._swapped, Qt.ConnectionType.QueuedConnection)
            self.window = v
            self.surface = QWidget.createWindowContainer(v, parent)
            self.surface.setObjectName("quick2-" + self.name)
            target = v
        self.surface.setGeometry(*self.geom)
        self.surface.show()
        self.surface.raise_()
        item = root.findChild(QObject, "view0")
        vw = views.VIEWS[self.name][0](ctrl, item, views._Images(self.tmp, self.name))
        vw.name = self.name
        if section is not None:
            vw.sync = section("quick2:view " + self.name, vw.sync)
        self.view = vw
        self.forwarder = _forwarder_class()(ctrl, self.request)
        target.installEventFilter(self.forwarder)
        self.sync()

    # -- when the view reads the controller ----------------------------------
    def hook(self, coalescer):
        """Sync right after each drain of *coalescer* (the attitude
        indicator's frame tick drains it, FIXCOAL1), and on what passes it."""
        if self.view is None or self._coalescer is coalescer:
            return
        self._coalescer = coalescer
        orig = coalescer.drain

        def drain(clock=False):
            busy = bool(coalescer._pending)
            orig(clock)
            if busy:
                self.sync()
        coalescer.drain = drain
        self._hook_items()

    def _hook_items(self):
        """Quality flags, aux data, and bool, int and str values reach the
        controller per message, past the coalescer (QUICK1's hook)."""
        import pyavtools.fix as fix
        items = getattr(fix.db, "_Database__items", {})
        direct = Qt.ConnectionType.DirectConnection
        for it in list(items.values()):
            if id(it) in self._hooked:
                continue
            self._hooked.add(id(it))
            for sig in (it.oldChanged, it.badChanged, it.failChanged, it.annunciateChanged,
                        it.auxChanged):
                sig.connect(self.request, direct)
            if it.dtype in (bool, int, str):
                it.valueChanged[it.dtype].connect(self.request, direct)

    def request(self, *_args):
        """Any thread: sync once, soon, on the GUI thread."""
        with self._lock:
            if self._requested:
                return
            self._requested = True
        QCoreApplication.postEvent(self, QEvent(_SYNC))

    def event(self, ev):
        if ev.type() == _SYNC:
            with self._lock:
                self._requested = False
            self.sync()
            return True
        return super().event(ev)

    def sync(self):
        if self.view is None:
            return False
        self.syncs += 1
        changed = self.view.sync()
        if changed:
            self.changes += 1
            if self.st is not None:
                self.st["paints"][self.win][self.name] += 1
                self.st["inst"][self.win][(self.name, id(self.view))] += 1
        return changed

    def _swapped(self):
        self.frames += 1


def build(main_window, mode, classes=("HSI",), **kw):
    """Move every shown instance of *classes* in *main_window*; returns the
    list of MainQuick."""
    return [MainQuick(c, mode, **kw) for c in find_controllers(main_window, classes)]


def hook_all(moved):
    """Hook each moved view to the running coalescer once main.py has
    installed it; returns whether it was there."""
    from pyefis import fix_coalesce
    c = fix_coalesce.coalescer
    if c is None:
        return False
    for m in moved:
        m.hook(c)
    return True

