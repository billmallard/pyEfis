# GLPASS1 (AER-9469, pyEfis#1141) prototype, a DDB_PATCH for
# tools/dual_display_bench.py. Throwaway: it changes how the gauges over the
# attitude indicator reach the glass, and nothing in the instruments.
#
# Every widget stacked above an AI in its parent and overlapping it (the PFD's
# tapes, HSI, readouts) is drawn at the end of the AI's own paint, into its
# QOpenGLWidget, instead of into Qt's raster backing store. Its update() and
# repaint() calls from Python (where pyEfis's instruments make them) are
# forwarded to the AI's viewport, so Qt never marks it dirty and a change still
# reaches the glass on the next frame. A QGraphicsView gauge (the tapes, the
# HSI) is dirtied by its scene from C++, so it is set to NoViewportUpdate and
# its scene's changed signal is forwarded; its transform and scroll calls run
# with the viewport's updates flagged off and are forwarded too (HSI rotates its
# view every frame). Any other update Qt makes from C++ still dirties
# the store; an event filter swallows that raster paint (the store's region is
# cleared to transparent first, so nothing stale shows) and counts it. The
# gauges stay visible and updates-enabled: touch and encoder focus still reach
# them. (setUpdatesEnabled(False) would stop Qt dirtying them at all, but
# QWidget.render() then skips their children.)
#
# GLPASS_MODE (default gl):
#   gl    each gauge renders straight onto the AI's GL painter, every AI paint
#         (QPainter on the GL widget; Qt's GL paint engine, its glyph cache)
#   img   each gauge renders into its own QImage (Qt's raster engine) only when
#         it asked for an update, and the AI paint draws the images (one
#         texture upload per changed gauge)
#   off   nothing changes (the patch's own overhead control)
# GLPASS_COMPTIME=1 also loads COMPOSE1's per-compose timer (comptime.py).
# GLPASS_SHOT=30,31 grabs the X screen at those seconds ($DDB_OUT.shotN.png;
# X11 only, the sandbox and the Beelink).
#
# Rewrites $DDB_OUT.glpass.json every GLPASS_DUMP_S (10) seconds: the gauges taken over, their renders,
# image redraws and reuses, forwarded updates, and any raster paint of a
# taken-over widget (must stay 0 after the handover).
import json

from PyQt6 import sip
import os
import time

from PyQt6.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer
from PyQt6.QtGui import QImage, QPainter, QRegion
from PyQt6.QtOpenGLWidgets import QOpenGLWidget
from PyQt6.QtWidgets import QGraphicsView, QWidget

from pyefis import gui as _gui
from pyefis.instruments.ai.ai_widget import AI

MODE = os.environ.get("GLPASS_MODE", "gl")
_out = os.environ["DDB_OUT"] + ".glpass.json"
_here = os.path.dirname(os.path.abspath(os.environ["DDB_PATCH"]))
if os.environ.get("GLPASS_COMPTIME") == "1":
    exec(compile(open(os.path.join(_here, "..", "compose1", "comptime.py")).read(),
                 "comptime.py", "exec"), {"__name__": "ddb_patch_comptime"})

_DRAW = QWidget.RenderFlag.DrawChildren
_BG = QWidget.RenderFlag.DrawWindowBackground
gp = {"mode": MODE, "gauges": [], "renders": 0, "img_redraws": 0, "img_reuses": 0,
      "forwards": 0, "raster_paints_after": 0, "gl_paints": 0, "ai_paints": 0,
      "handover_t": None, "render_ns": 0, "raster_by": {}, "quiet_calls": 0}
_ais = {}          # id(ai) -> {"ai": ai, "gauges": [top widgets], "img": {}, "dirty": set()}
_owner = {}        # id(widget in a gauge subtree) -> (ai id, top widget id)
_in_render = [False]
_keep = []         # the patched wrappers: a collected wrapper loses its forwarders


class _RasterWatch(QObject):
    """Swallows and counts Paint events a taken-over widget gets outside our
    render (a raster repaint Qt started)."""

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Paint and not _in_render[0]:
            gp["raster_paints_after"] += 1
            k = type(obj).__name__ + "<" + type(QObject.parent(obj)).__name__
            gp["raster_by"][k] = gp["raster_by"].get(k, 0) + 1
            return True
        return False


_watch = _RasterWatch()


def _forwarder(aid, gid):
    def fwd(*_a, **_k):
        gp["forwards"] += 1
        rec = _ais.get(aid)
        if rec is not None:
            rec["dirty"].add(gid)
            rec["ai"].viewport().update()
    return fwd


_VIEW_CALLS = ("setTransform", "resetTransform", "rotate", "scale", "translate", "shear",
               "centerOn", "ensureVisible", "fitInView", "setSceneRect")
_UD = Qt.WidgetAttribute.WA_UpdatesDisabled


def _quiet(view, meth, fwd):
    def call(*a, **k):
        vp = view.viewport()
        was = vp.testAttribute(_UD)
        vp.setAttribute(_UD, True)
        try:
            return meth(view, *a, **k)
        finally:
            vp.setAttribute(_UD, was)
            gp["quiet_calls"] += 1
            fwd()
    return call


def _take_over(ai):
    """Hand every widget stacked above `ai` and overlapping it to its GL pass."""
    rec = _ais.setdefault(id(ai), {"ai": ai, "gauges": [], "img": {}, "dirty": set()})
    par = ai.parentWidget()
    if par is None:
        return
    sibs = [c for c in par.children() if isinstance(c, QWidget)]
    try:
        above = sibs[sibs.index(ai) + 1:]
    except ValueError:
        return
    have = {id(g) for g in rec["gauges"]}
    for g in above:
        if id(g) in have or g.isWindow() or not g.isVisible():
            continue
        if isinstance(g, QOpenGLWidget) or g.findChildren(QOpenGLWidget):
            continue
        if not g.geometry().intersects(ai.geometry()):
            continue
        for w in [g] + g.findChildren(QWidget):
            _owner[id(w)] = (id(ai), id(g))
            _keep.append(w)
            f = _forwarder(id(ai), id(g))
            w.update = f      # Python callers find the instance attribute first
            w.repaint = f
            w.installEventFilter(_watch)
            if isinstance(w, QGraphicsView):
                # A scene marks its views dirty from C++; take that path
                # over too: the view no longer updates on scene changes,
                # the scene's changed signal is forwarded instead.
                w.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.NoViewportUpdate)
                sc = QGraphicsView.scene(w)   # instruments shadow scene()
                if sc is not None:
                    sc.changed.connect(f)
                # A view transform or scroll marks the viewport dirty from
                # C++ whatever the update mode (QGraphicsView::setTransform
                # -> updateAll). Run those calls with the viewport's updates
                # flagged off (the attribute, not setUpdatesEnabled, which
                # would call update() when turned back on), then forward.
                for name in _VIEW_CALLS:
                    setattr(w, name, _quiet(w, getattr(QGraphicsView, name), f))
        rec["gauges"].append(g)
        rec["dirty"].add(id(g))
        gp["gauges"].append({"class": type(g).__name__,
                             "ptrs": [hex(sip.unwrapinstance(w)) for w in [g] + g.findChildren(QWidget)],
                             "rect": [g.x(), g.y(), g.width(), g.height()],
                             "children": len(g.findChildren(QWidget))})
        # Clear what the raster store last held under it.
        par.update(g.geometry())
    if rec["gauges"] and gp["handover_t"] is None:
        gp["handover_t"] = time.time()
    ai.viewport().update()


def _draw_gauges(ai):
    rec = _ais.get(id(ai))
    if not rec or not rec["gauges"]:
        return
    vp = ai.viewport()
    win = ai.window()
    t0 = time.perf_counter_ns()
    p = QPainter(vp)
    _in_render[0] = True
    try:
        for g in rec["gauges"]:
            if not g.isVisible():
                continue
            off = vp.mapFrom(win, g.mapTo(win, QPoint(0, 0)))
            flags = _DRAW | (_BG if g.autoFillBackground() else QWidget.RenderFlag(0))
            if MODE == "img":
                img = rec["img"].get(id(g))
                dpr = vp.devicePixelRatioF()
                if (img is None or id(g) in rec["dirty"]
                        or img.width() != int(g.width() * dpr)
                        or img.height() != int(g.height() * dpr)):
                    if img is None or img.width() != int(g.width() * dpr) \
                            or img.height() != int(g.height() * dpr):
                        img = QImage(int(g.width() * dpr), int(g.height() * dpr),
                                     QImage.Format.Format_ARGB32_Premultiplied)
                        img.setDevicePixelRatio(dpr)
                        rec["img"][id(g)] = img
                    img.fill(0)
                    ip = QPainter(img)
                    QWidget.render(g, ip, QPoint(0, 0), QRegion(), flags)
                    ip.end()
                    gp["img_redraws"] += 1
                else:
                    gp["img_reuses"] += 1
                p.drawImage(off, img)
            else:
                QWidget.render(g, p, off, QRegion(), flags)
            gp["renders"] += 1
        rec["dirty"].clear()
    finally:
        _in_render[0] = False
        p.end()
    gp["render_ns"] += time.perf_counter_ns() - t0
    gp["gl_paints"] += 1


_orig_paint = AI.paintEvent


def _paint(self, event):
    _orig_paint(self, event)
    gp["ai_paints"] += 1
    if MODE != "off" and not self.terrain_only:
        _draw_gauges(self)


AI.paintEvent = _paint
_orig_init = _gui.initialize


def _initialize(*a, **k):
    r = _orig_init(*a, **k)

    def scan():
        if MODE == "off":
            return
        for w in _gui.windows:
            for ai in w.findChildren(AI):
                if ai.isVisible() and not ai.terrain_only:
                    _take_over(ai)

    def dump():
        with open(_out, "w") as f:
            json.dump(gp, f, indent=1)

    def shot(i):
        # X11 only: the X server's copy of the main window's screen (the
        # window is full-screen on it), GL panels included.
        win = _gui.mainWindow.window()
        win.screen().grabWindow(0).save("%s.shot%d.png" % (os.environ["DDB_OUT"], i))

    t = QTimer()
    t.timeout.connect(scan)
    t.start(2000)
    _gui._glpass_timer = t
    d = QTimer()
    d.timeout.connect(dump)
    d.start(int(float(os.environ.get("GLPASS_DUMP_S", "10")) * 1000))
    _gui._glpass_dump = d
    for i, s in enumerate(x for x in os.environ.get("GLPASS_SHOT", "").split(",") if x):
        QTimer.singleShot(int(float(s) * 1000), lambda i=i: shot(i))
    return r


_gui.initialize = _initialize
