#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""RENDER1 (pyEfis#1145): draw spike.py's picture with one drawing stack and
measure what it costs the GUI thread, the other threads, and the GPU.

    python3 tools/render1/bench.py --backend B [--layout one|full] [--windows 1|2]
        [--hz 30|60] [--warm 5] [--secs 20] [--json OUT] [--capture PNG --at T]

Backends (each draws the same picture; see the record for what differs):

  widget        today's stack: one QWidget per instrument, Python QPainter, raster
  widget-gl     today's stack on the GPU: one QOpenGLWidget for the window, Python
                QPainter on Qt's GL paint engine (GLPASS1's direction)
  dev-hsi       dev's real HSI widget (instruments/hsi), for scale against the spike
  quick-painted Qt Quick, each instrument a QQuickPaintedItem painted from Python
  quick-sg      Qt Quick, the picture as scene-graph items (Image, Rectangle,
                Text); Python only sets properties
  quick-widget  quick-sg's scene in a QQuickWidget inside a widget window: how
                Qt Quick sits beside today's widgets (rendered on the GUI thread)
  rhi           one QRhiWidget for the window, the picture as one textured
                triangle batch built in Python/numpy (--rhi-api gl|vulkan)
  skia          skia-python on the GPU in a QOpenGLWindow, Python draw calls
  wgpu          wgpu-py in a rendercanvas Qt widget, the same batch as rhi
  cxx           the picture painted by a compiled C++ core (spike_core.cpp) through
                the widget's QPainter; Python keeps the model
  cxx-threads   the C++ core rendering each instrument into its own QImage on
                worker threads (ctypes drops the GIL); the GUI thread blits them

The frame clock is a GUI-thread timer at --hz. Each tick computes every
instrument's state (string formatting included, standing in for FIX setters)
and asks for a frame. Measured over --secs after --warm:

  frames/s      the slowest instrument's frames with a new state (DSP3h's rule)
  gui busy      wall time of the GUI thread's outermost events (FRAME1's
                count: a paint waiting on the GPU is busy)
  gui cpu       the GUI thread's own CPU time; threads: every thread's CPU
  gpu           the process's DRM engine time (/proc/self/fdinfo)
"""

import argparse
import ctypes
import glob
import json
import math
import os
import platform
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

ap = argparse.ArgumentParser()
ap.add_argument("--backend", required=True)
ap.add_argument("--layout", default="one", choices=["one", "full"])
ap.add_argument("--windows", type=int, default=1, choices=[1, 2])
ap.add_argument("--hz", type=float, default=30.0)
ap.add_argument("--warm", type=float, default=5.0)
ap.add_argument("--secs", type=float, default=20.0)
ap.add_argument("--json")
ap.add_argument("--capture")
ap.add_argument("--at", type=float, default=3.0)
ap.add_argument("--rhi-api", default="gl", choices=["gl", "vulkan"])
ap.add_argument("--main-output", default=os.environ.get("R1_MAIN_OUTPUT", ""))
ap.add_argument("--second-output", default=os.environ.get("R1_SECOND_OUTPUT", ""))
ap.add_argument("--label", default="")
args = ap.parse_args()
B = args.backend

if B == "dev-hsi":
    sys.path.insert(0, REPO)
    sys.path.insert(0, os.path.join(REPO, "src"))
    from tools import render_instrument as ri  # noqa: F401,E402  (mock FIX db)

from PyQt6 import QtCore  # noqa: E402
from PyQt6.QtCore import QRectF, QSize, Qt, QTimer  # noqa: E402
from PyQt6.QtGui import QColor, QGuiApplication, QImage, QPainter  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

import spike  # noqa: E402

GUI_TID = threading.get_native_id()

# ----------------------------------------------------------------- layout

if args.layout == "one":
    WINDOWS = [(432, 425, 1, 1)]          # the Pi 5 panel's HSI (HSIPAINT1)
    if args.windows == 2:
        WINDOWS.append((432, 425, 1, 1))
else:
    WINDOWS = [(1920, 1200, 3, 2)]
    if args.windows == 2:
        WINDOWS.append((1920, 1080, 3, 2))


def cells(win):
    W, H, cols, rows = win
    w, h = W // cols, H // rows
    return [(c * w, r * h, w, h) for r in range(rows) for c in range(cols)]


# ---------------------------------------------------------------- metrics

def _read(p):
    try:
        with open(p) as f:
            return f.read()
    except OSError:
        return None


def thread_cpu():
    hz = os.sysconf("SC_CLK_TCK")
    out = {}
    for d in glob.glob("/proc/self/task/*"):
        st = _read(d + "/stat")
        if not st:
            continue
        f = st.rsplit(")", 1)[1].split()
        name = (_read(d + "/comm") or "?").strip()
        out[int(os.path.basename(d))] = (name, (int(f[11]) + int(f[12])) / hz)
    return out


def proc_cpu(pid):
    st = _read("/proc/%d/stat" % pid)
    if not st:
        return None
    f = st.rsplit(")", 1)[1].split()
    return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")


def drm_engine_ns(pid):
    clients = {}
    for fd in glob.glob("/proc/%d/fdinfo/*" % pid):
        txt = _read(fd)
        if not txt or "drm-client-id" not in txt:
            continue
        cid, eng = None, {}
        for line in txt.splitlines():
            k, _, v = line.partition(":")
            v = v.strip()
            if k == "drm-client-id":
                cid = v
            elif k.startswith("drm-engine-") and v.endswith("ns"):
                eng[k[len("drm-engine-"):]] = int(v.split()[0])
        if cid is not None and cid not in clients:
            clients[cid] = eng
    out = {}
    for e in clients.values():
        for k, v in e.items():
            out[k] = out.get(k, 0) + v
    return out


def compositor_pid():
    for name in ("labwc", "Xorg", "weston"):
        for d in glob.glob("/proc/[0-9]*"):
            if (_read(d + "/comm") or "").strip() == name:
                return int(os.path.basename(d)), name
    return None, None


class Probe:
    """GUI-thread busy time as FRAME1 counts it: the wall time of every
    outermost event the GUI thread delivers (QApplication.notify), so a paint
    that waits on the GPU counts as busy. Events of other threads are skipped."""

    def __init__(self):
        self.depth = 0
        self.busy = 0.0
        self.events = 0

    def busy_now(self):
        return self.busy


PROBE = Probe()


class App(QApplication):
    def notify(self, receiver, event):
        if threading.get_native_id() != GUI_TID:
            return super().notify(receiver, event)
        pr = PROBE
        if pr.depth:
            pr.depth += 1
            try:
                return super().notify(receiver, event)
            finally:
                pr.depth -= 1
        pr.depth = 1
        t = time.perf_counter()
        try:
            return super().notify(receiver, event)
        finally:
            pr.busy += time.perf_counter() - t
            pr.events += 1
            pr.depth = 0


def schedstat(tid):
    s = _read("/proc/self/task/%d/schedstat" % tid)
    return [int(x) for x in s.split()[:2]] if s else [0, 0]


# ---------------------------------------------------------------- backends

class Base:
    """A backend owns its windows, takes states per tick, counts frames."""

    def __init__(self):
        self.windows = []          # top-level QWidget / QWindow per window
        self.counters = []         # one list per instrument: frames drawn with a new state

    def push(self, states):
        raise NotImplementedError

    def frames(self):
        return [c[0] for c in self.counters]

    def grab(self, wi):
        return self.windows[wi].grab().toImage()


class SpikeWidget(QWidget):
    def __init__(self, parent, g, rose, counter):
        super().__init__(parent)
        self.g, self.rose, self.counter = g, rose, counter
        self.st, self.fresh = None, False
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    def paintEvent(self, ev):
        if self.st is None:
            return
        p = QPainter(self)
        self.draw(p)
        p.end()
        if self.fresh:
            self.counter[0] += 1
            self.fresh = False

    def draw(self, p):
        spike.paint(p, self.g, self.st, self.rose)


class WidgetBackend(Base):
    def __init__(self, cls=SpikeWidget):
        super().__init__()
        self.items = []
        for win in WINDOWS:
            top = QWidget()
            top.resize(win[0], win[1])
            for (x, y, w, h) in cells(win):
                g = spike.Geo(w, h)
                c = [0]
                it = cls(top, g, spike.make_rose(g), c)
                it.setGeometry(x, y, w, h)
                self.items.append(it)
                self.counters.append(c)
            self.windows.append(top)

    def push(self, states):
        for it, st in zip(self.items, states):
            it.st, it.fresh = st, True
            it.update()


class GLWidgetBackend(Base):
    def __init__(self):
        super().__init__()
        from PyQt6.QtOpenGLWidgets import QOpenGLWidget
        be = self

        class Canvas(QOpenGLWidget):
            def __init__(self, win):
                super().__init__()
                self.parts = [(x, y, spike.Geo(w, h)) for (x, y, w, h) in cells(win)]
                self.roses = [spike.make_rose(g) for (_, _, g) in self.parts]
                self.sts, self.fresh = None, False
                self.counter = [0]
                be.counters.append(self.counter)

            def paintGL(self):
                if self.sts is None:
                    return
                p = QPainter(self)
                for (x, y, g), rose, st in zip(self.parts, self.roses, self.sts):
                    p.save()
                    p.translate(x, y)
                    p.setClipRect(QRectF(0, 0, g.w, g.h))
                    spike.paint(p, g, st, rose)
                    p.restore()
                p.end()
                if self.fresh:
                    self.counter[0] += 1
                    self.fresh = False

        for win in WINDOWS:
            c = Canvas(win)
            c.resize(win[0], win[1])
            self.windows.append(c)

    def push(self, states):
        i = 0
        for c in self.windows:
            n = len(c.parts)
            c.sts, c.fresh = states[i:i + n], True
            i += n
            c.update()

    def grab(self, wi):
        return self.windows[wi].grabFramebuffer()


class DevHsiBackend(Base):
    """dev's HSI, driven through the mock FIX database like HSIPAINT1's bench."""

    def __init__(self):
        super().__init__()
        sys.path.insert(0, os.path.join(REPO, "tools"))
        import pyavtools.fix as fix
        from pyefis.instruments.hsi import HSI
        import bench_hsi_paint as bhp
        import pyefis.hmi as hmi
        ri._load_fonts()
        ri._setup_fix()
        if hmi.actions is None:
            hmi.initialize({})
        self.fix = fix
        bhp._seed(87.0)
        be = self

        class CountingHSI(HSI):
            def paintEvent(self, ev):
                super().paintEvent(ev)
                if getattr(self, "_fresh", False):
                    self._counter[0] += 1
                    self._fresh = False

        self.items = []
        for win in WINDOWS:
            top = QWidget()
            top.setStyleSheet("background: black")
            top.resize(win[0], win[1])
            for (x, y, w, h) in cells(win):
                hsi = CountingHSI(top, cdi_enabled=True, gsi_enabled=False,
                                  font_family=spike.FONT_FAMILY)
                for k, v in dict(bg_opacity=30, heading_bug_enabled=True, needle_width=2,
                                 track_indicator_enabled=True, track_min_speed=20).items():
                    if hasattr(hsi, k):
                        setattr(hsi, k, v)
                hsi.setGeometry(x, y, w, h)
                hsi._counter = [0]
                be.counters.append(hsi._counter)
                self.items.append(hsi)
            self.windows.append(top)

    def push(self, states):
        st = states[0]
        for it in self.items:
            it._fresh = True
        f = self.fix.db
        f.set_value("HEAD", st["hdg"])
        f.set_value("CDI", st["cdi"])
        f.set_value("GS", 110.0 + 5.0 * math.sin(time.monotonic()))
        f.set_value("TRACKM", (st["hdg"] + 5.0) % 360.0)


class QuickBase(Base):
    """Shared by the two Qt Quick backends: one QQuickView per window."""

    QML_IMPORTS = 'import QtQuick 2.15\n'
    WIDGET = False

    def make_views(self, body_for_cell, header=""):
        from PyQt6.QtQuick import QQuickView
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix="render1-")
        self.items = []
        for wi, win in enumerate(WINDOWS):
            parts = []
            for ci, (x, y, w, h) in enumerate(cells(win)):
                parts.append(body_for_cell(wi, ci, x, y, w, h))
            qml = self.QML_IMPORTS + header + "Rectangle { color: 'black'; width: %d; height: %d\n%s\n}\n" % (
                win[0], win[1], "\n".join(parts))
            path = os.path.join(self.tmp, "win%d.qml" % wi)
            with open(path, "w") as f:
                f.write(qml)
            if self.WIDGET:
                # Qt Quick inside the widget tree: rendered by the GUI thread
                # into a texture the widget window composes.
                from PyQt6.QtQuickWidgets import QQuickWidget
                v = QQuickWidget()
                v.setResizeMode(QQuickWidget.ResizeMode.SizeRootObjectToView)
                ready = QQuickWidget.Status.Ready
            else:
                v = QQuickView()
                v.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
                ready = QQuickView.Status.Ready
            v.setSource(QtCore.QUrl.fromLocalFile(path))
            if v.status() != ready:
                raise SystemExit("QML errors: %s" % [e.toString() for e in v.errors()])
            v.resize(win[0], win[1])
            root = v.rootObject()
            for ci in range(len(cells(win))):
                self.items.append(root.findChild(QtCore.QObject, "inst%d_%d" % (wi, ci)))
            c = [0]
            self.counters.append(c)
            sig = v.quickWindow().afterRendering if self.WIDGET else v.frameSwapped
            sig.connect(lambda c=c, v=v: self._swapped(c, v))
            v._fresh = False
            self.windows.append(v)

    def _swapped(self, c, v):
        if v._fresh:
            c[0] += 1
            v._fresh = False

    def mark(self):
        for v in self.windows:
            v._fresh = True

    def grab(self, wi):
        w = self.windows[wi]
        return w.grabFramebuffer() if self.WIDGET else w.grabWindow()


class QuickPaintedBackend(QuickBase):
    def __init__(self):
        super().__init__()
        from PyQt6.QtQml import qmlRegisterType
        from PyQt6.QtQuick import QQuickPaintedItem

        class SpikePainted(QQuickPaintedItem):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.g = self.rose = self.st = None

            def paint(self, p):
                if self.st is None:
                    return
                if self.g is None or self.g.w != self.width():
                    self.g = spike.Geo(int(self.width()), int(self.height()))
                    self.rose = spike.make_rose(self.g)
                spike.paint(p, self.g, self.st, self.rose)

        qmlRegisterType(SpikePainted, "Render1", 1, 0, "SpikePainted")
        self.make_views(lambda wi, ci, x, y, w, h:
                        "SpikePainted { objectName: 'inst%d_%d'; x: %d; y: %d; width: %d; height: %d }"
                        % (wi, ci, x, y, w, h), header="import Render1 1.0\n")

    def push(self, states):
        self.mark()
        for it, st in zip(self.items, states):
            it.st = st
            it.update()


class QuickSgBackend(QuickBase):
    """The picture as scene-graph items. Sprites are the atlas's own
    drawings (tinted copies), so the pixels sampled match the GPU batch."""

    def __init__(self):
        super().__init__()
        self.make_views(self._cell)

    def _sprites(self, g, key):
        from PyQt6.QtGui import QPainter as QP
        at = spike.Atlas(g)
        d = os.path.join(self.tmp, key)
        os.makedirs(d, exist_ok=True)
        out = {}
        for name, color in (("rose", None), ("bug", spike.CYAN), ("arrow", spike.MAGENTA),
                            ("tofrom", spike.MAGENTA), ("aircraft", None), ("lubber", None),
                            ("dot", None)):
            u = at.uv[name]
            S = at.size
            img = at.image.copy(round(u[0] * S), round(u[1] * S), u[4], u[5])
            if color is not None:
                img = img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
                p = QP(img)
                p.setCompositionMode(QP.CompositionMode.CompositionMode_SourceIn)
                p.fillRect(img.rect(), color)
                p.end()
            path = os.path.join(d, name + ".png")
            img.save(path)
            ox, oy = at.uv.get(name + "@origin", (-u[4] / 2.0, -u[5] / 2.0))
            out[name] = (path, ox, oy, u[4], u[5])
        return out

    def _cell(self, wi, ci, x, y, w, h):
        g = spike.Geo(w, h)
        key = "%dx%d" % (w, h)
        if not hasattr(self, "_sp"):
            self._sp = {}
        if key not in self._sp:
            self._sp[key] = self._sprites(g, key)
        sp = self._sp[key]

        def img(name, extra=""):
            p, ox, oy, sw, sh = sp[name]
            return ("Image { source: 'file://%s'; x: %s; y: %s; width: %d; height: %d; smooth: true; %s }"
                    % (p, ox, oy, sw, sh, extra))
        R, nw = g.R, g.needle_w
        lw = max(1.0, g.s * 0.004)
        reads = []
        for rect, ti, px, centred in spike.readout_rects(g):
            reads.append(
                "Rectangle { x: %f; y: %f; width: %f; height: %f; color: 'black'; border.color: 'white';"
                " border.width: %f }" % (rect.x() - lw / 2, rect.y() - lw / 2, rect.width() + lw,
                                        rect.height() + lw, lw))
            reads.append(
                "Text { x: %f; y: %f; width: %f; height: %f; text: inst.t%d; color: 'white';"
                " font.family: '%s'; font.pixelSize: %d; verticalAlignment: Text.AlignVCenter;"
                " horizontalAlignment: %s }" % (
                    rect.x() + (0 if centred else px * 0.3), rect.y(), rect.width(), rect.height(), ti,
                    spike.FONT_FAMILY, px, "Text.AlignHCenter" if centred else "Text.AlignLeft"))
        dots = "\n".join(img("dot", "") .replace("x: %s;" % sp["dot"][1], "x: %f;" % (k * R + sp["dot"][1]))
                         for k in (-0.5, -0.25, 0.25, 0.5))
        comp = "Spike%dx%d" % (w, h)
        path = os.path.join(self.tmp, comp + ".qml")
        if not os.path.exists(path):
            with open(path, "w") as f:
                f.write(self.QML_IMPORTS + self._component(g, sp, w, h, img, R, nw, reads, dots))
        return "%s { objectName: 'inst%d_%d'; x: %d; y: %d }" % (comp, wi, ci, x, y)

    def _component(self, g, sp, w, h, img, R, nw, reads, dots):
        return """Item { id: inst; width: %(w)d; height: %(h)d; clip: true
  property real hdg: 0; property real bug: 120; property real crs: 70; property real cdi: 0; property int tofrom: 1
  property string t0; property string t1; property string t2; property string t3; property string t4
  Item { x: %(cx)f; y: %(cy)f
    Item { rotation: -inst.hdg
      %(rose)s
      Item { rotation: inst.bug; %(bug)s } }
    Item { rotation: inst.crs - inst.hdg
      Rectangle { x: %(nx)f; y: %(hy)f; width: %(nw)f; height: %(nh)f; color: '#ff00ff'; antialiasing: true }
      Rectangle { x: %(nx)f; y: %(ty)f; width: %(nw)f; height: %(nh)f; color: '#ff00ff'; antialiasing: true }
      %(arrow)s
      Rectangle { x: inst.cdi * %(half)f - %(hnw)f; y: %(cdy)f; width: %(nw)f; height: %(cdh)f; color: '#ff00ff'; antialiasing: true }
      Item { rotation: inst.tofrom > 0 ? 0 : 180
        Item { x: inst.tofrom * inst.cdi * %(half)f; y: %(tfy)f; %(tofrom)s } }
      %(dots)s }
    %(aircraft)s
    Item { y: %(my)f; %(lubber)s } }
  %(reads)s
}""" % dict(w=w, h=h, cx=g.cx, cy=g.cy, rose=img("rose"), bug=img("bug"),
            nx=-nw / 2, hy=-R * 0.86, nw=nw, nh=R * 0.51, ty=R * 0.35, arrow=img("arrow"),
            half=R * 0.5, hnw=nw / 2, cdy=-R * 0.30, cdh=R * 0.60, tfy=-R * 0.2, tofrom=img("tofrom"),
            dots=dots, aircraft=img("aircraft"), my=-g.R, lubber=img("lubber"), reads="\n  ".join(reads))

    def push(self, states):
        self.mark()
        for it, st in zip(self.items, states):
            it.setProperty("hdg", st["hdg"])
            it.setProperty("bug", st["bug"])
            it.setProperty("crs", st["crs"])
            it.setProperty("cdi", st["cdi"])
            it.setProperty("tofrom", st["tofrom"])
            for k, s in enumerate(st["texts"]):
                it.setProperty("t%d" % k, s)


class QuickWidgetBackend(QuickSgBackend):
    WIDGET = True


def _qsb(name):
    from PyQt6.QtGui import QShader
    with open(os.path.join(HERE, "shaders", name + ".qsb"), "rb") as f:
        return QShader.fromSerialized(QtCore.QByteArray(f.read()))


class RhiBackend(Base):
    def __init__(self):
        super().__init__()
        from PyQt6.QtGui import (QRhiBuffer, QRhiDepthStencilClearValue, QRhiGraphicsPipeline,
                                 QRhiSampler, QRhiShaderResourceBinding, QRhiShaderStage,
                                 QRhiTexture, QRhiVertexInputAttribute, QRhiVertexInputBinding,
                                 QRhiVertexInputLayout, QRhiViewport)
        from PyQt6.QtWidgets import QRhiWidget
        be = self
        api = QRhiWidget.Api.Vulkan if args.rhi_api == "vulkan" else QRhiWidget.Api.OpenGL

        class Canvas(QRhiWidget):
            def __init__(self, win):
                super().__init__()
                self.setApi(api)
                self.parts = [(x, y, spike.Geo(w, h)) for (x, y, w, h) in cells(win)]
                self.atlases = {}
                for (_, _, g) in self.parts:
                    self.atlases.setdefault((g.w, g.h), spike.Atlas(g))
                self.atlas = next(iter(self.atlases.values()))
                assert len(self.atlases) == 1
                self.sts, self.fresh, self.pipe, self.rhi_ = None, False, None, None
                self.counter = [0]
                be.counters.append(self.counter)

            def initialize(self, cb):
                rhi = self.rhi()
                if self.rhi_ is not rhi:
                    self.pipe, self.rhi_ = None, rhi
                if self.pipe is not None:
                    return
                self.cap = 8 * 4 * 6 * 2000 * len(self.parts)
                self.vbuf = rhi.newBuffer(QRhiBuffer.Type.Dynamic, QRhiBuffer.UsageFlag.VertexBuffer, self.cap)
                self.vbuf.create()
                self.ubuf = rhi.newBuffer(QRhiBuffer.Type.Dynamic, QRhiBuffer.UsageFlag.UniformBuffer, 16)
                self.ubuf.create()
                n = self.atlas.size
                self.tex = rhi.newTexture(QRhiTexture.Format.RGBA8, QSize(n, n))
                self.tex.create()
                self.smp = rhi.newSampler(QRhiSampler.Filter.Linear, QRhiSampler.Filter.Linear,
                                          QRhiSampler.Filter.None_, QRhiSampler.AddressMode.ClampToEdge,
                                          QRhiSampler.AddressMode.ClampToEdge)
                self.smp.create()
                self.srb = rhi.newShaderResourceBindings()
                self.srb.setBindings([
                    QRhiShaderResourceBinding.uniformBuffer(
                        0, QRhiShaderResourceBinding.StageFlag.VertexStage, self.ubuf),
                    QRhiShaderResourceBinding.sampledTexture(
                        1, QRhiShaderResourceBinding.StageFlag.FragmentStage, self.tex, self.smp)])
                self.srb.create()
                p = rhi.newGraphicsPipeline()
                p.setShaderStages([QRhiShaderStage(QRhiShaderStage.Type.Vertex, _qsb("quad.vert")),
                                   QRhiShaderStage(QRhiShaderStage.Type.Fragment, _qsb("quad.frag"))])
                lay = QRhiVertexInputLayout()
                lay.setBindings([QRhiVertexInputBinding(32)])
                lay.setAttributes([
                    QRhiVertexInputAttribute(0, 0, QRhiVertexInputAttribute.Format.Float2, 0),
                    QRhiVertexInputAttribute(0, 1, QRhiVertexInputAttribute.Format.Float2, 8),
                    QRhiVertexInputAttribute(0, 2, QRhiVertexInputAttribute.Format.Float4, 16)])
                p.setVertexInputLayout(lay)
                tb = QRhiGraphicsPipeline.TargetBlend()
                tb.enable = True
                tb.srcColor = QRhiGraphicsPipeline.BlendFactor.One
                tb.dstColor = QRhiGraphicsPipeline.BlendFactor.OneMinusSrcAlpha
                tb.srcAlpha = QRhiGraphicsPipeline.BlendFactor.One
                tb.dstAlpha = QRhiGraphicsPipeline.BlendFactor.OneMinusSrcAlpha
                p.setTargetBlends([tb])
                p.setShaderResourceBindings(self.srb)
                # PyQt6 6.12 does not bind QRhiRenderTarget::renderPassDescriptor();
                # QRhiWidget's target is a texture target, whose compatible
                # descriptor is accepted by the pipeline.
                from PyQt6 import sip
                from PyQt6.QtGui import QRhiTextureRenderTarget
                rt = sip.cast(self.renderTarget(), QRhiTextureRenderTarget)
                self.rpd = rt.newCompatibleRenderPassDescriptor()
                p.setRenderPassDescriptor(self.rpd)
                p.create()
                self.pipe = p
                self.pending = rhi.nextResourceUpdateBatch()
                img = self.atlas.image.convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied)
                self.pending.uploadTexture(self.tex, img)

            def render(self, cb):
                rhi = self.rhi()
                rub = self.pending if self.pending is not None else rhi.nextResourceUpdateBatch()
                self.pending = None
                b = spike.Batch(self.atlas)
                for (x, y, g), st in zip(self.parts, self.sts or []):
                    b.instance(g, st, x, y)
                data = b.array().tobytes()
                sz = self.renderTarget().pixelSize()
                sy = -2.0 / sz.height() if rhi.isYUpInNDC() else 2.0 / sz.height()
                import struct
                rub.updateDynamicBuffer(self.ubuf, 0, struct.pack(
                    "4f", 2.0 / sz.width(), sy, -1.0, 1.0 if rhi.isYUpInNDC() else -1.0))
                rub.updateDynamicBuffer(self.vbuf, 0, data)
                cb.beginPass(self.renderTarget(), QColor(0, 0, 0), QRhiDepthStencilClearValue(1.0, 0), rub)
                cb.setGraphicsPipeline(self.pipe)
                cb.setViewport(QRhiViewport(0, 0, sz.width(), sz.height()))
                cb.setShaderResources()
                cb.setVertexInput(0, [(self.vbuf, 0)])
                cb.draw(len(data) // 32)
                cb.endPass()
                if self.fresh:
                    self.counter[0] += 1
                    self.fresh = False

        for win in WINDOWS:
            c = Canvas(win)
            c.resize(win[0], win[1])
            self.windows.append(c)

    def push(self, states):
        i = 0
        for c in self.windows:
            n = len(c.parts)
            c.sts, c.fresh = states[i:i + n], True
            i += n
            c.update()

    def grab(self, wi):
        return self.windows[wi].grabFramebuffer()


class SkiaBackend(Base):
    def __init__(self):
        super().__init__()
        import skia
        from PyQt6.QtOpenGL import QOpenGLWindow
        be = self
        self.skia = skia

        class Win(QOpenGLWindow):
            def __init__(self, win):
                super().__init__()
                self.parts = [(x, y, spike.Geo(w, h)) for (x, y, w, h) in cells(win)]
                self.sts, self.fresh, self.ctx = None, False, None
                self.counter = [0]
                be.counters.append(self.counter)

            def initializeGL(self):
                # Skia's native GL lookup is GLX; under Wayland or eglfs the
                # context Qt made is EGL, so hand Skia an EGL interface.
                if QGuiApplication.platformName() in ("wayland", "eglfs"):
                    self.ctx = skia.GrDirectContext.MakeGL(skia.GrGLInterface.MakeEGL())
                else:
                    self.ctx = skia.GrDirectContext.MakeGL()
                if self.ctx is None:
                    print("skia: GrDirectContext.MakeGL() failed on %s" % QGuiApplication.platformName(),
                          file=sys.stderr, flush=True)
                    os._exit(3)
                self.rose = {}
                for (_, _, g) in self.parts:
                    key = (g.w, g.h)
                    if key not in self.rose:
                        q = spike.make_rose(g).convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied)
                        b = q.constBits()
                        b.setsize(q.sizeInBytes())
                        im = skia.Image.fromarray(
                            __import__("numpy").frombuffer(bytes(b), dtype="uint8").reshape(q.height(), q.width(), 4),
                            colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kPremul_AlphaType)
                        self.rose[key] = im.makeTextureImage(self.ctx)
                self.tf = skia_typeface(skia)

            def paintGL(self):
                if self.sts is None:
                    return
                self.ctx.resetContext()
                dpr = self.devicePixelRatio()
                w, h = int(self.width() * dpr), int(self.height() * dpr)
                target = skia.GrBackendRenderTarget(
                    w, h, 0, 8, skia.GrGLFramebufferInfo(self.defaultFramebufferObject(), 0x8058))
                surf = skia.Surface.MakeFromBackendRenderTarget(
                    self.ctx, target, skia.kBottomLeft_GrSurfaceOrigin, skia.kRGBA_8888_ColorType, None)
                c = surf.getCanvas()
                for (x, y, g), st in zip(self.parts, self.sts):
                    c.save()
                    c.translate(x, y)
                    c.clipRect(skia.Rect.MakeWH(g.w, g.h))
                    skia_paint(skia, c, g, st, self.rose[(g.w, g.h)], self.tf)
                    c.restore()
                surf.flushAndSubmit()
                if self.fresh:
                    self.counter[0] += 1
                    self.fresh = False

        for win in WINDOWS:
            wn = Win(win)
            wn.resize(win[0], win[1])
            self.windows.append(wn)

    def push(self, states):
        i = 0
        for c in self.windows:
            n = len(c.parts)
            c.sts, c.fresh = states[i:i + n], True
            i += n
            c.update()

    def grab(self, wi):
        return self.windows[wi].grabFramebuffer()


def skia_typeface(skia):
    """DejaVu Sans Condensed from its file: Skia's own font lookup does not
    always see the family Qt finds. The Beelink has no Condensed face; Qt
    falls back to DejaVu Sans there, so Skia does the same."""
    cands = [os.environ.get("R1_FONT_FILE", ""),
             "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for c in cands:
        if c and os.path.exists(c):
            return skia.Typeface.MakeFromFile(c)
    return skia.Typeface.MakeDefault()


def skia_paint(skia, c, g, st, rose, tf):
    """spike.paint, in Skia calls."""
    black = skia.Paint(Color=skia.ColorBLACK)
    c.drawRect(skia.Rect.MakeWH(g.w, g.h), black)
    aa = dict(AntiAlias=True)
    c.save()
    c.translate(g.cx, g.cy)
    c.rotate(-st["hdg"])
    c.drawImage(rose, -g.rose_px / 2.0, -g.rose_px / 2.0, skia.SamplingOptions(skia.FilterMode.kLinear))
    c.rotate(st["bug"])
    c.drawPath(_skpath(skia, spike._bug_poly(g)), skia.Paint(Color=skia.ColorCYAN, **aa))
    c.restore()
    c.save()
    c.translate(g.cx, g.cy)
    c.rotate(st["crs"] - st["hdg"])
    R, nw = g.R, g.needle_w
    mag = skia.Paint(Color=skia.ColorMAGENTA, **aa)
    c.drawRect(skia.Rect.MakeXYWH(-nw / 2, -R * 0.86, nw, R * 0.51), mag)
    c.drawRect(skia.Rect.MakeXYWH(-nw / 2, R * 0.35, nw, R * 0.51), mag)
    c.drawPath(_skpath(skia, spike._arrow_poly(g)), mag)
    dx = st["cdi"] * R * 0.5
    c.drawRect(skia.Rect.MakeXYWH(dx - nw / 2, -R * 0.30, nw, R * 0.60), mag)
    tfv = st["tofrom"]
    p = skia.Path()
    p.moveTo(dx, -R * 0.2 * tfv - g.s * 0.03 * tfv)
    p.lineTo(dx + g.s * 0.025, -R * 0.2 * tfv)
    p.lineTo(dx - g.s * 0.025, -R * 0.2 * tfv)
    p.close()
    c.drawPath(p, mag)
    ring = skia.Paint(Color=skia.ColorWHITE, Style=skia.Paint.kStroke_Style,
                      StrokeWidth=max(1.5, g.s * 0.004), **aa)
    for k in (-0.5, -0.25, 0.25, 0.5):
        c.drawCircle(k * R, 0, g.s * 0.012, ring)
    c.restore()
    c.save()
    c.translate(g.cx, g.cy)
    white = skia.Paint(Color=skia.ColorWHITE, **aa)
    s = g.s
    for (x, y, w, h) in ((-s * 0.008, -s * 0.07, s * 0.016, s * 0.12), (-s * 0.06, -s * 0.02, s * 0.12, s * 0.014),
                         (-s * 0.025, s * 0.04, s * 0.05, s * 0.01)):
        c.drawRect(skia.Rect.MakeXYWH(x, y, w, h), white)
    a = g.s * 0.03
    p = skia.Path()
    p.moveTo(0, -g.R + a * 0.9)
    p.lineTo(a * 0.5, -g.R - a * 0.1)
    p.lineTo(-a * 0.5, -g.R - a * 0.1)
    p.close()
    c.drawPath(p, white)
    c.restore()
    lw = max(1.0, g.s * 0.004)
    stroke = skia.Paint(Color=skia.ColorWHITE, Style=skia.Paint.kStroke_Style, StrokeWidth=lw, **aa)
    for rect, ti, px, centred in spike.readout_rects(g):
        r = skia.Rect.MakeXYWH(rect.x(), rect.y(), rect.width(), rect.height())
        c.drawRect(r, black)
        c.drawRect(r, stroke)
        f = skia.Font(tf, px)
        f.setEdging(skia.Font.Edging.kAntiAlias)
        txt = st["texts"][ti]
        tw = f.measureText(txt)
        m = f.getMetrics()
        tx = rect.x() + (rect.width() - tw) / 2 if centred else rect.x() + px * 0.3
        ty = rect.y() + rect.height() / 2 - (m.fAscent + m.fDescent) / 2
        c.drawString(txt, tx, ty, f, white)


def _skpath(skia, poly):
    p = skia.Path()
    for i in range(poly.count()):
        pt = poly.at(i)
        (p.moveTo if i == 0 else p.lineTo)(pt.x(), pt.y())
    p.close()
    return p


class WgpuBackend(Base):
    def __init__(self):
        super().__init__()
        import numpy as np
        import wgpu
        from rendercanvas.qt import QRenderWidget
        be = self
        self.np = np
        adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
        self.adapter_info = dict(adapter.info)
        dev = adapter.request_device_sync()
        self.dev = dev
        with open(os.path.join(HERE, "shaders", "quad.wgsl")) as f:
            shader = dev.create_shader_module(code=f.read())

        class Win:
            pass

        for win in WINDOWS:
            wd = Win()
            wd.parts = [(x, y, spike.Geo(w, h)) for (x, y, w, h) in cells(win)]
            wd.atlas = spike.Atlas(wd.parts[0][2])
            wd.sts, wd.fresh = None, False
            wd.counter = [0]
            be.counters.append(wd.counter)
            # rendercanvas caps a canvas at 30 frames/s unless told otherwise,
            # and on Qt presents by reading every frame back into a QImage
            # ("bitmap") unless asked to present to the window's own surface.
            cv = QRenderWidget(update_mode="ondemand", max_fps=1000,
                               present_method=os.environ.get(
                                   "R1_WGPU_PRESENT", "bitmap" if args.capture else "screen"))
            cv.resize(win[0], win[1])
            ctx = cv.get_wgpu_context() if hasattr(cv, "get_wgpu_context") else cv.get_context("wgpu")
            fmt = ctx.get_preferred_format(adapter).replace("-srgb", "")  # blend as Qt does
            ctx.configure(device=dev, format=fmt, alpha_mode="opaque")
            n = wd.atlas.size
            tex = dev.create_texture(size=(n, n, 1), format=wgpu.TextureFormat.rgba8unorm,
                                     usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST)
            dev.queue.write_texture({"texture": tex}, wd.atlas.rgba(),
                                    {"bytes_per_row": n * 4, "rows_per_image": n}, (n, n, 1))
            smp = dev.create_sampler(mag_filter="linear", min_filter="linear")
            wd.ubuf = dev.create_buffer(size=16, usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST)
            wd.cap = 8 * 4 * 6 * 2000 * len(wd.parts)
            wd.vbuf = dev.create_buffer(size=wd.cap, usage=wgpu.BufferUsage.VERTEX | wgpu.BufferUsage.COPY_DST)
            bgl = dev.create_bind_group_layout(entries=[
                {"binding": 0, "visibility": wgpu.ShaderStage.VERTEX, "buffer": {"type": "uniform"}},
                {"binding": 1, "visibility": wgpu.ShaderStage.FRAGMENT, "texture": {}},
                {"binding": 2, "visibility": wgpu.ShaderStage.FRAGMENT, "sampler": {}}])
            wd.bg = dev.create_bind_group(layout=bgl, entries=[
                {"binding": 0, "resource": {"buffer": wd.ubuf}},
                {"binding": 1, "resource": tex.create_view()},
                {"binding": 2, "resource": smp}])
            blend = {"color": {"src_factor": "one", "dst_factor": "one-minus-src-alpha", "operation": "add"},
                     "alpha": {"src_factor": "one", "dst_factor": "one-minus-src-alpha", "operation": "add"}}
            wd.pipe = dev.create_render_pipeline(
                layout=dev.create_pipeline_layout(bind_group_layouts=[bgl]),
                vertex={"module": shader, "entry_point": "vs", "buffers": [{
                    "array_stride": 32, "attributes": [
                        {"format": "float32x2", "offset": 0, "shader_location": 0},
                        {"format": "float32x2", "offset": 8, "shader_location": 1},
                        {"format": "float32x4", "offset": 16, "shader_location": 2}]}]},
                primitive={"topology": "triangle-list"},
                fragment={"module": shader, "entry_point": "fs", "targets": [{"format": fmt, "blend": blend}]})
            wd.ctx, wd.cv, wd.size = ctx, cv, win[:2]
            cv.request_draw(lambda wd=wd: self._draw(wd))
            self.windows.append(cv)
            setattr(cv, "_r1", wd)

    def _draw(self, wd):
        if wd.sts is None:
            return
        import struct
        b = spike.Batch(wd.atlas)
        for (x, y, g), st in zip(wd.parts, wd.sts):
            b.instance(g, st, x, y)
        data = b.array()
        tex = wd.ctx.get_current_texture()
        w, h = tex.size[0], tex.size[1]
        sx, sy = w / wd.size[0], h / wd.size[1]
        self.dev.queue.write_buffer(wd.ubuf, 0, struct.pack("4f", 2.0 / w * sx, -2.0 / h * sy, -1.0, 1.0))
        self.dev.queue.write_buffer(wd.vbuf, 0, data.tobytes())
        enc = self.dev.create_command_encoder()
        rp = enc.begin_render_pass(color_attachments=[{
            "view": tex.create_view(), "load_op": "clear", "store_op": "store", "clear_value": (0, 0, 0, 1)}])
        rp.set_pipeline(wd.pipe)
        rp.set_bind_group(0, wd.bg)
        rp.set_vertex_buffer(0, wd.vbuf)
        rp.draw(len(data) // 8)
        rp.end()
        self.dev.queue.submit([enc.finish()])
        if wd.fresh:
            wd.counter[0] += 1
            wd.fresh = False

    def push(self, states):
        i = 0
        for cv in self.windows:
            wd = cv._r1
            n = len(wd.parts)
            wd.sts, wd.fresh = states[i:i + n], True
            i += n
            cv.request_draw()

    def grab(self, wi):
        cv = self.windows[wi]
        wd = cv._r1
        img = cv.snapshot() if hasattr(cv, "snapshot") else None
        if img is None:
            return cv.grab().toImage()
        a = self.np.ascontiguousarray(self.np.asarray(img))
        q = QImage(a.data, a.shape[1], a.shape[0], a.shape[1] * 4, QImage.Format.Format_RGBA8888)
        return q.copy()


# ------------------------------------------------------------ C++ core

class _St(ctypes.Structure):
    _fields_ = [("w", ctypes.c_double), ("h", ctypes.c_double), ("hdg", ctypes.c_double),
                ("bug", ctypes.c_double), ("crs", ctypes.c_double), ("cdi", ctypes.c_double),
                ("tofrom", ctypes.c_double), ("texts", ctypes.c_char_p * 5)]


def _core():
    lib = ctypes.CDLL(os.environ.get("R1_CORE", os.path.join(HERE, "build", "libspike_core.so")))
    lib.spike_paint.argtypes = [ctypes.c_void_p, ctypes.POINTER(_St), ctypes.c_void_p]
    lib.spike_render.argtypes = [ctypes.c_void_p, ctypes.POINTER(_St), ctypes.c_void_p]
    return lib


def _st(g, st):
    s = _St(g.w, g.h, st["hdg"], st["bug"], st["crs"], st["cdi"], float(st["tofrom"]))
    for k, t in enumerate(st["texts"]):
        s.texts[k] = t.encode("utf-8")
    return s


def _ptr(obj):
    from PyQt6 import sip
    return sip.unwrapinstance(obj)


class CxxWidget(SpikeWidget):
    lib = None

    def draw(self, p):
        s = _st(self.g, self.st)
        self.lib.spike_paint(_ptr(p), ctypes.byref(s), _ptr(self.rose))


class CxxBackend(WidgetBackend):
    def __init__(self):
        CxxWidget.lib = _core()
        super().__init__(CxxWidget)


class BlitWidget(SpikeWidget):
    def draw(self, p):
        p.drawImage(0, 0, self.st)


class CxxThreadsBackend(WidgetBackend):
    """Each instrument renders into its own QImage on a worker thread; the
    GUI thread blits the finished images 1:1. One frame of latency."""

    def __init__(self):
        from concurrent.futures import ThreadPoolExecutor
        self.lib = _core()
        super().__init__(BlitWidget)
        self.pool = ThreadPoolExecutor(max_workers=int(os.environ.get("R1_WORKERS", "4")))
        self.futs = None
        self.bufs = [[QImage(int(it.g.w), int(it.g.h), QImage.Format.Format_ARGB32_Premultiplied)
                      for _ in range(2)] for it in self.items]
        self.flip = 0

    def _job(self, img, g, st, rose):
        s = _st(g, st)
        self.lib.spike_render(_ptr(img), ctypes.byref(s), _ptr(rose))
        return img

    def push(self, states):
        if self.futs is not None:
            if not all(f.done() for f in self.futs):
                return                      # the workers are behind: skip this tick
            for it, f in zip(self.items, self.futs):
                it.st, it.fresh = f.result(), True
                it.update()
            self.flip ^= 1
        self.futs = [self.pool.submit(self._job, self.bufs[i][self.flip], it.g, st, it.rose)
                     for i, (it, st) in enumerate(zip(self.items, states))]


BACKENDS = {"widget": WidgetBackend, "widget-gl": GLWidgetBackend, "dev-hsi": DevHsiBackend,
            "quick-painted": QuickPaintedBackend, "quick-sg": QuickSgBackend,
            "quick-widget": QuickWidgetBackend, "rhi": RhiBackend,
            "skia": SkiaBackend, "wgpu": WgpuBackend, "cxx": CxxBackend, "cxx-threads": CxxThreadsBackend}


# ------------------------------------------------------------------- run

def place(app, w, wi):
    """Title the window for labwc's DDB-MAIN/DDB-SECOND output rules (FRAME1),
    move it onto its named screen (X11), and show it; full-window scenes go
    full screen."""
    title = "DDB-MAIN" if wi == 0 else "DDB-SECOND"
    name = args.main_output if wi == 0 else args.second_output
    w.setTitle(title) if hasattr(w, "setTitle") else w.setWindowTitle(title)
    for s in app.screens():
        if name and s.name() == name:
            g = s.geometry()
            w.setPosition(g.x(), g.y()) if hasattr(w, "setPosition") else w.move(g.x(), g.y())
    if args.layout == "full" and not args.capture:
        w.showFullScreen()
    else:
        w.show()


def main():
    if B.startswith("quick") and os.environ.get("QSG_RENDER_LOOP") is None:
        os.environ["QSG_RENDER_LOOP"] = "threaded"
    if B == "quick-sg" and args.rhi_api == "vulkan":
        os.environ["QSG_RHI_BACKEND"] = "vulkan"
    if B == "skia":
        from PyQt6.QtGui import QSurfaceFormat
        f = QSurfaceFormat()
        f.setStencilBufferSize(8)
        QSurfaceFormat.setDefaultFormat(f)
    app = App(sys.argv)
    be = BACKENDS[B]()
    for wi, w in enumerate(be.windows):
        place(app, w, wi)

    def states(t):
        out, i = [], 0
        for win in WINDOWS:
            for _ in cells(win):
                out.append(spike.state(t, i))
                i += 1
        return out

    if args.capture:
        for _ in range(3):
            be.push(states(args.at))
            t_end = time.monotonic() + 1.0
            while time.monotonic() < t_end:
                app.processEvents()
                time.sleep(0.01)
        img = be.grab(0)
        img.save(args.capture)
        print(json.dumps({"capture": args.capture, "size": [img.width(), img.height()]}))
        return 0

    probe = PROBE
    t0 = time.monotonic()
    ticks = [0]
    mark = {}
    comp_pid, comp_name = compositor_pid()

    def tick():
        be.push(states(time.monotonic() - t0))
        ticks[0] += 1

    def snap():
        return {"t": time.perf_counter(), "busy": probe.busy_now(), "events": probe.events,
                "sched": schedstat(GUI_TID), "ticks": ticks[0],
                "frames": be.frames(), "threads": thread_cpu(), "gpu": drm_engine_ns(os.getpid()),
                "comp": proc_cpu(comp_pid) if comp_pid else None,
                "comp_gpu": drm_engine_ns(comp_pid) if comp_pid else {}}

    def start():
        mark["a"] = snap()
        QTimer.singleShot(int(args.secs * 1000), stop)

    def stop():
        mark["b"] = snap()
        app.quit()

    timer = QTimer()
    timer.setTimerType(Qt.TimerType.PreciseTimer)
    timer.timeout.connect(tick)
    timer.start(max(1, int(round(1000.0 / args.hz))))
    QTimer.singleShot(int(args.warm * 1000), start)
    app.exec()
    a, b = mark["a"], mark["b"]
    wall = b["t"] - a["t"]
    frames = [y - x for x, y in zip(a["frames"], b["frames"])]
    thr = []
    for tid, (name, cpu) in b["threads"].items():
        c0 = a["threads"].get(tid, (name, 0.0))[1]
        thr.append({"tid": tid, "name": name, "gui": tid == GUI_TID,
                    "cpu_ms_s": round(1000.0 * (cpu - c0) / wall, 1)})
    thr.sort(key=lambda r: -r["cpu_ms_s"])
    gui_cpu = next((r["cpu_ms_s"] for r in thr if r["gui"]), None)
    busy = 1000.0 * (b["busy"] - a["busy"]) / wall
    sched_run = (b["sched"][0] - a["sched"][0]) / 1e6 / wall
    sched_wait = (b["sched"][1] - a["sched"][1]) / 1e6 / wall
    fps = min(frames) / wall if frames else 0.0
    gpu = {k: round(100.0 * (b["gpu"].get(k, 0) - a["gpu"].get(k, 0)) / (wall * 1e9), 1) for k in b["gpu"]}
    comp_gpu = {k: round(100.0 * (b["comp_gpu"].get(k, 0) - a["comp_gpu"].get(k, 0)) / (wall * 1e9), 1)
                for k in b["comp_gpu"]}
    import PyQt6.QtCore as qc
    import subprocess
    try:
        rev = subprocess.run(["git", "-C", HERE, "rev-parse", "--short", "HEAD"], capture_output=True,
                             text=True, timeout=5).stdout.strip()
    except Exception:
        rev = None
    rec = {
        "rev": rev, "label": args.label, "backend": B, "layout": args.layout, "windows": args.windows,
        "hz": args.hz, "secs": round(wall, 2), "rhi_api": args.rhi_api if B in ("rhi", "quick-sg") else None,
        "platform": QGuiApplication.platformName(), "qt": qc.QT_VERSION_STR, "qt_runtime": qc.qVersion(),
        "pyqt": qc.PYQT_VERSION_STR, "python": platform.python_version(), "host": platform.node(),
        "instruments": len(frames),
        "frames_s_min": round(fps, 2), "frames_s_each": [round(f / wall, 2) for f in frames],
        "ticks_s": round((b["ticks"] - a["ticks"]) / wall, 2),
        "gui_busy_ms_s": round(busy, 1), "gui_cpu_ms_s": gui_cpu,
        "gui_sched_run_ms_s": round(sched_run, 1), "gui_runq_wait_ms_s": round(sched_wait, 1),
        "gui_events_s": round((b["events"] - a["events"]) / wall, 1),
        "gui_busy_ms_per_frame": round(busy / fps, 2) if fps else None,
        "proc_cpu_cores": round(sum(r["cpu_ms_s"] for r in thr) / 1000.0, 3),
        "threads": [r for r in thr if r["cpu_ms_s"] >= 1.0],
        "gpu_busy_pct": gpu, "compositor": comp_name,
        "compositor_cpu_ms_s": round(1000.0 * (b["comp"] - a["comp"]) / wall, 1) if comp_pid else None,
        "compositor_gpu_pct": comp_gpu,
        "env": {k: os.environ.get(k) for k in ("QSG_RENDER_LOOP", "QSG_RHI_BACKEND", "QT_QPA_PLATFORM",
                                               "R1_WORKERS") if os.environ.get(k)},
    }
    if B == "wgpu":
        rec["adapter"] = {k: be.adapter_info.get(k) for k in ("backend_type", "device", "adapter_type")}
        rec["wgpu_present_asked"] = os.environ.get("R1_WGPU_PRESENT", "screen")
        rec["wgpu_present_to_screen"] = [getattr(w, "_present_to_screen", None) for w in be.windows]
    print(json.dumps(rec))
    if args.json:
        with open(args.json, "w") as f:
            json.dump(rec, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
