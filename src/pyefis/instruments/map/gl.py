#  SPDX-License-Identifier: GPL-2.0-or-later
#  MAPGL1 (AER-9468, pyEfis#1142): PROTOTYPE, not for merging.
#
#  The moving map's window-image layers -- terrain, chart, rivers, roads,
#  radar and airspace, the six layers under z 20 that worker threads build
#  as north-up images -- are drawn by the GPU: a QOpenGLWidget child under
#  the map holds each window image as a texture (Qt's GL paint engine keeps
#  one per QImage, uploaded when the image is new) and turns, scales and
#  places it with the painter's transform. Everything else the map draws --
#  the screen-space layers (rings, airways, airports, fixes, navaids, the
#  flight plan, traffic, glide) and the overlay (ownship, the ND, the chip,
#  the legends, the rail, the panel, the pointer) -- is painted by the CPU
#  as on ``dev``, into a transparent child widget over the GL one, so Qt's
#  compose blends it over the textures.
#
#  ``gl_layers: true`` on a moving_map turns it on. Airspace is split: its
#  window image goes to the GPU, its labels stay with the CPU layers.

import json
import math
import os
import time

from PyQt6.QtCore import Qt
from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QPainter, QTransform
from PyQt6.QtOpenGLWidgets import QOpenGLWidget
from PyQt6.QtWidgets import QWidget

#: the layers whose paint is a window-image blit (airspace: and its labels)
GPU_LAYERS = frozenset(("terrain", "charts", "rivers", "roads", "nexrad",
                        "airspace"))


class GLStats:
    """What the GL child did: paints, their time, and the window images it
    met for the first time (each one a texture upload in that paint)."""

    def __init__(self):
        self.paints = 0
        self.paint_ms = 0.0
        self.upload_paints = 0
        self.upload_paint_ms = 0.0
        self.uploads = 0
        self.upload_mpx = 0.0
        self._seen = {}

    def note_images(self, images):
        """Count the images not drawn before; returns how many."""
        n = 0
        live = {}
        for img in images:
            k = img.cacheKey()
            live[k] = True
            if k not in self._seen:
                n += 1
                self.uploads += 1
                self.upload_mpx += img.width() * img.height() / 1e6
        self._seen = live
        return n


class MapGLBase(QOpenGLWidget):
    """The GPU half: the background and the window-image layers, at the
    transform the CPU half's layer image was drawn at."""

    def __init__(self, owner):
        super().__init__(owner)
        self._owner = owner
        self.stats = GLStats()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        #: the map's ``gl_smooth`` option: filter every window image
        self.smooth = bool(getattr(owner, "gl_smooth", False))

    def paintGL(self):
        t0 = time.perf_counter()
        m = self._owner
        turn = m.gl_turn_mode()
        x = m._transform() if turn else m.gl_frame_transform()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        drawn = []
        p.drawImage = _recording(p.drawImage, drawn)
        m.paint_gpu_layers(p, x, self.smooth)
        if turn:
            img, xv = m.gl_vector_entry()
            p.save()
            p.setTransform(vector_transform(x, xv))
            if abs(x.rot - xv.rot) > 1e-9:
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawImage(QPointF(0.0, 0.0), img)
            p.restore()
        p.end()
        new = self.stats.note_images(drawn)
        ms = (time.perf_counter() - t0) * 1000.0
        self.stats.paints += 1
        self.stats.paint_ms += ms
        if new:
            self.stats.upload_paints += 1
            self.stats.upload_paint_ms += ms
        self._dump()

    def _dump(self):
        """MAPGL_STATS=<path>: the counters as one JSON line every 5 s."""
        path = os.environ.get("MAPGL_STATS")
        now = time.monotonic()
        if not path or now - getattr(self, "_last_dump", 0.0) < 5.0:
            return
        self._last_dump = now
        st = dict(vars(self.stats))
        st.pop("_seen", None)
        st.update(t=now, window=self.window().objectName(), w=self.width(), h=self.height())
        with open(path, "a") as fh:
            fh.write(json.dumps(st) + "\n")


def vector_transform(x, xv):
    """Carry a screen image drawn at transform *xv* onto the screen at *x*:
    turned by the change in rotation about the view centre, moved to where
    that centre is now, snapped to whole pixels."""
    c = x.to_screen(xv.lat0, xv.lon0)
    t = QTransform()
    t.translate(round(c.x()), round(c.y()))
    t.rotate(-math.degrees(x.rot - xv.rot))
    t.translate(-xv.cx, -xv.cy)
    return t


def _recording(draw, out):
    def drawImage(*args):
        for a in args:
            if hasattr(a, "cacheKey") and hasattr(a, "width"):
                out.append(a)
        return draw(*args)
    return drawImage


class MapCPUOverlay(QWidget):
    """The CPU half: the map's own paint, less the window-image layers,
    over a transparent background."""

    def __init__(self, owner):
        super().__init__(owner)
        self._owner = owner
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAutoFillBackground(False)

    def paintEvent(self, event):
        self._owner.paint_map(event, self)
