#  SPDX-License-Identifier: GPL-2.0-or-later
"""RENDER1 (pyEfis#1145): the one picture every drawing stack is asked to draw.

A reduced HSI with the parts that cost on the real one (instruments/hsi): a
compass rose with 72 ticks and 12 labels, cached once as an image and turned
every frame; a heading bug; a course pointer with its deviation bar, dots and
TO/FROM arrow; the aircraft symbol and lubber line; a heading readout and four
corner readouts whose text changes every frame. Nothing here reads FIX: the
model is a function of time, so every backend draws the same state.

Two forms of the same picture:

* ``paint(p, rect, st, rose)`` draws it with a QPainter (today's stack, Qt
  Quick's painted item, and the C++ core's reference: spike_core.cpp is a
  line-for-line port).
* ``Batch`` lays it out as textured, coloured triangles over one atlas
  (``Atlas``) for the GPU-scene backends (QRhi, wgpu). The rose, bug, arrow
  and glyphs are sprites from the same QPainter drawings, so the GPU path
  samples the same pixels the painter path draws.
"""

import math

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QImage,
                         QPainter, QPainterPath, QPen, QPolygonF)

FONT_FAMILY = "DejaVu Sans Condensed"
WHITE = QColor(255, 255, 255)
CYAN = QColor(0, 255, 255)
MAGENTA = QColor(255, 0, 255)
BLACK = QColor(0, 0, 0)
LABELS = {0: "N", 30: "3", 60: "6", 90: "E", 120: "12", 150: "15", 180: "S",
          210: "21", 240: "24", 270: "W", 300: "30", 330: "33"}


class Geo:
    """Every size in the picture, from the instrument's rect."""

    def __init__(self, w, h):
        s = float(min(w, h))
        self.w, self.h, self.s = float(w), float(h), s
        self.cx, self.cy = w / 2.0, h * 0.56
        self.R = 0.36 * s
        self.rose_px = int(math.ceil(2 * self.R + 4))
        self.label_px = max(8, round(0.075 * s))
        self.read_px = max(7, round(0.05 * s))
        self.hdg_px = max(8, round(0.07 * s))
        self.needle_w = max(2.0, 0.018 * s)


def state(t, i=0):
    """The model at time t (s) for instance i: a 10 deg/s turn (FRAME1's
    feed), a swinging needle, and readouts that change every frame."""
    hdg = (87.0 + 10.0 * t + 17.0 * i) % 360.0
    gs = 110.0 + 5.0 * math.sin(t + i)
    dis = 12.4 - (0.03 * t) % 12.0
    ete = int(dis / max(gs, 1.0) * 3600.0)
    return {
        "hdg": hdg, "bug": 120.0, "crs": 70.0,
        "cdi": 0.6 * math.sin(0.5 * t + i), "tofrom": 1 if math.sin(0.1 * t) >= 0 else -1,
        "texts": ("%03d°" % (round(hdg) % 360 or 360),
                  "DTK 070°", "GS %3.0fKT" % gs, "DIS %4.1fNM" % dis,
                  "ETE %02d:%02d" % divmod(ete, 60)),
    }


def font(px, bold=False):
    f = QFont(FONT_FAMILY)
    f.setPixelSize(int(px))
    f.setBold(bold)
    return f


def make_rose(g):
    """The rose card: ticks and labels, transparent, centred, unrotated."""
    n = g.rose_px
    img = QImage(n, n, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    p.translate(n / 2.0, n / 2.0)
    pen = QPen(WHITE, max(1.5, g.s * 0.005))
    p.setPen(pen)
    for d in range(0, 360, 5):
        p.save()
        p.rotate(d)
        inner = g.R * (0.88 if d % 10 == 0 else 0.93)
        p.drawLine(QPointF(0, -inner), QPointF(0, -g.R))
        if d in LABELS:
            p.setFont(font(g.label_px, bold=True))
            fm = QFontMetricsF(p.font())
            txt = LABELS[d]
            p.drawText(QPointF(-fm.horizontalAdvance(txt) / 2.0, -g.R * 0.74 + fm.ascent() / 2.0), txt)
        p.restore()
    p.end()
    return img


def _bug_poly(g):
    r, w = g.R, g.s * 0.045
    return QPolygonF([QPointF(-w, -r - w * 0.6), QPointF(-w * 0.35, -r - w * 0.6),
                      QPointF(0, -r), QPointF(w * 0.35, -r - w * 0.6),
                      QPointF(w, -r - w * 0.6), QPointF(w, -r + w * 0.15),
                      QPointF(-w, -r + w * 0.15)])


def _arrow_poly(g):
    a = g.s * 0.05
    return QPolygonF([QPointF(0, -g.R * 0.86 - a * 0.2), QPointF(a * 0.6, -g.R * 0.86 + a),
                      QPointF(-a * 0.6, -g.R * 0.86 + a)])


def _aircraft_path(g):
    s = g.s
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.WindingFill)
    path.addRect(QRectF(-s * 0.008, -s * 0.07, s * 0.016, s * 0.12))
    path.addRect(QRectF(-s * 0.06, -s * 0.02, s * 0.12, s * 0.014))
    path.addRect(QRectF(-s * 0.025, s * 0.04, s * 0.05, s * 0.01))
    return path


def readout_rects(g):
    """(rect, text index, pixel size, centred) for the five readouts."""
    bw, bh = g.s * 0.30, g.read_px * 1.6
    m = g.s * 0.02
    hw, hh = g.s * 0.20, g.hdg_px * 1.4
    return [
        (QRectF(g.cx - hw / 2, g.cy - g.R - g.s * 0.055 - hh, hw, hh), 0, g.hdg_px, True),
        (QRectF(m, m, bw, bh), 1, g.read_px, False),
        (QRectF(g.w - m - bw, m, bw, bh), 2, g.read_px, False),
        (QRectF(m, g.h - m - bh, bw, bh), 3, g.read_px, False),
        (QRectF(g.w - m - bw, g.h - m - bh, bw, bh), 4, g.read_px, False),
    ]


def paint(p, g, st, rose):
    """Draw the picture into (0, 0, g.w, g.h) of painter p."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.fillRect(QRectF(0, 0, g.w, g.h), BLACK)
    # Rose, turned by -heading (the dev HSI caches its rose and turns the image too)
    p.save()
    p.translate(g.cx, g.cy)
    p.rotate(-st["hdg"])
    p.drawImage(QPointF(-g.rose_px / 2.0, -g.rose_px / 2.0), rose)
    # Heading bug on the card
    p.rotate(st["bug"])
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(CYAN)
    p.drawPolygon(_bug_poly(g))
    p.restore()
    # Course pointer, deviation bar, dots, TO/FROM
    p.save()
    p.translate(g.cx, g.cy)
    p.rotate(st["crs"] - st["hdg"])
    R, nw = g.R, g.needle_w
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(MAGENTA)
    p.drawRect(QRectF(-nw / 2, -R * 0.86, nw, R * 0.51))
    p.drawRect(QRectF(-nw / 2, R * 0.35, nw, R * 0.51))
    p.drawPolygon(_arrow_poly(g))
    dx = st["cdi"] * R * 0.5
    p.drawRect(QRectF(dx - nw / 2, -R * 0.30, nw, R * 0.60))
    tf = QPolygonF([QPointF(dx, -R * 0.2 * st["tofrom"] - g.s * 0.03 * st["tofrom"]),
                    QPointF(dx + g.s * 0.025, -R * 0.2 * st["tofrom"]),
                    QPointF(dx - g.s * 0.025, -R * 0.2 * st["tofrom"])])
    p.drawPolygon(tf)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(WHITE, max(1.5, g.s * 0.004)))
    dr = g.s * 0.012
    for k in (-0.5, -0.25, 0.25, 0.5):
        p.drawEllipse(QPointF(k * R, 0), dr, dr)
    p.restore()
    # Aircraft symbol and lubber line (fixed)
    p.save()
    p.translate(g.cx, g.cy)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(WHITE)
    p.drawPath(_aircraft_path(g))
    a = g.s * 0.03
    p.drawPolygon(QPolygonF([QPointF(0, -g.R + a * 0.9), QPointF(a * 0.5, -g.R - a * 0.1),
                             QPointF(-a * 0.5, -g.R - a * 0.1)]))
    p.restore()
    # Readouts: boxes and text that changes every frame
    pen = QPen(WHITE, max(1.0, g.s * 0.004))
    for rect, ti, px, centred in readout_rects(g):
        p.setPen(pen)
        p.setBrush(BLACK)
        p.drawRect(rect)
        p.setFont(font(px))
        flags = Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignHCenter if centred
                                                 else Qt.AlignmentFlag.AlignLeft)
        p.drawText(rect.adjusted(px * 0.3, 0, 0, 0) if not centred else rect, flags,
                   st["texts"][ti])


# ---------------------------------------------------------------- GPU batch

GLYPHS = "0123456789°.:DTKGSINMEN "


class Atlas:
    """One RGBA8 texture: a white texel, the rose, the bug, the arrow, the
    TO/FROM triangle, the aircraft symbol, the dot ring, and every glyph the
    readouts use at both sizes. ``uv[name] = (u0, v0, u1, v1, w, h)``."""

    def __init__(self, g):
        self.g = g
        self.size = 2048 if g.rose_px > 700 else 1024
        img = QImage(self.size, self.size, QImage.Format.Format_RGBA8888_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.uv = {}
        x, y, rowh = 0, 0, 0

        def place(name, w, h, draw):
            nonlocal x, y, rowh
            w, h = int(math.ceil(w)) + 2, int(math.ceil(h)) + 2
            if x + w > self.size:
                x, y, rowh = 0, y + rowh, 0
            p.save()
            p.translate(x + 1, y + 1)
            draw(p)
            p.restore()
            S = float(self.size)
            self.uv[name] = ((x + 1) / S, (y + 1) / S, (x + w - 1) / S, (y + h - 1) / S, w - 2, h - 2)
            x += w
            rowh = max(rowh, h)

        place("white", 4, 4, lambda q: q.fillRect(QRectF(0, 0, 4, 4), WHITE))
        rose = make_rose(g)
        place("rose", g.rose_px, g.rose_px, lambda q: q.drawImage(0, 0, rose))
        self._sprite(place, "bug", _bug_poly(g).boundingRect(), lambda q: q.drawPolygon(_bug_poly(g)))
        self._sprite(place, "arrow", _arrow_poly(g).boundingRect(), lambda q: q.drawPolygon(_arrow_poly(g)))
        tri = QPolygonF([QPointF(0, -g.s * 0.03), QPointF(g.s * 0.025, 0), QPointF(-g.s * 0.025, 0)])
        self._sprite(place, "tofrom", tri.boundingRect(), lambda q: q.drawPolygon(tri))
        self._sprite(place, "aircraft", _aircraft_path(g).boundingRect(),
                     lambda q: q.drawPath(_aircraft_path(g)))
        a = g.s * 0.03
        lub = QPolygonF([QPointF(0, a * 0.9), QPointF(a * 0.5, -a * 0.1), QPointF(-a * 0.5, -a * 0.1)])
        self._sprite(place, "lubber", lub.boundingRect(), lambda q: q.drawPolygon(lub))
        dr, lw = g.s * 0.012, max(1.5, g.s * 0.004)
        ring = QRectF(-dr - lw, -dr - lw, 2 * (dr + lw), 2 * (dr + lw))

        def _ring(q):
            q.setBrush(Qt.BrushStyle.NoBrush)
            q.setPen(QPen(WHITE, lw))
            q.drawEllipse(QPointF(0, 0), dr, dr)
        self._sprite(place, "dot", ring, _ring, fill=False)
        self.adv = {}
        for px in sorted({g.read_px, g.hdg_px}):
            f = font(px)
            fm = QFontMetricsF(f)
            self.asc = getattr(self, "asc", {})
            self.asc[px] = fm.ascent()
            for ch in GLYPHS:
                w = max(1.0, fm.horizontalAdvance(ch))
                self.adv[(px, ch)] = fm.horizontalAdvance(ch)

                def _glyph(q, ch=ch, f=f, fm=fm):
                    q.setFont(f)
                    q.setPen(WHITE)
                    q.drawText(QPointF(0, fm.ascent()), ch)
                place((px, ch), w, fm.height(), _glyph)
        p.end()
        self.image = img

    def _sprite(self, place, name, br, draw, fill=True):
        br = br.adjusted(-1, -1, 1, 1)

        def _d(q):
            q.translate(-br.left(), -br.top())
            if fill:
                q.setPen(Qt.PenStyle.NoPen)
                q.setBrush(WHITE)
            draw(q)
        place(name, br.width(), br.height(), _d)
        self.uv[name + "@origin"] = (br.left(), br.top())

    def rgba(self):
        b = self.image.constBits()
        b.setsize(self.image.sizeInBytes())
        return bytes(b)


def _rot(a_deg):
    a = math.radians(a_deg)
    return math.cos(a), math.sin(a)


class Batch:
    """Builds one frame of triangles: x, y (pixels), u, v, r, g, b, a."""

    FLOATS = 8

    def __init__(self, atlas):
        self.at = atlas
        self.v = []

    def quad(self, corners, uv, color):
        u0, v0, u1, v1 = uv[:4]
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = corners
        r, g, b, a = color
        self.v += [x0, y0, u0, v0, r, g, b, a, x1, y1, u1, v0, r, g, b, a, x2, y2, u1, v1, r, g, b, a,
                   x0, y0, u0, v0, r, g, b, a, x2, y2, u1, v1, r, g, b, a, x3, y3, u0, v1, r, g, b, a]

    def rect(self, ox, oy, x, y, w, h, color, rot=None, name="white"):
        """Axis-aligned rect at (x, y, w, h) in a frame turned by rot about (ox, oy)."""
        pts = ((x, y), (x + w, y), (x + w, y + h), (x, y + h))
        if rot is not None:
            c, s = rot
            pts = tuple((ox + px * c - py * s, oy + px * s + py * c) for px, py in pts)
        else:
            pts = tuple((ox + px, oy + py) for px, py in pts)
        uv = self.at.uv[name]
        if name == "white":
            uv = ((uv[0] + uv[2]) / 2, (uv[1] + uv[3]) / 2) * 2
        self.quad(pts, uv, color)

    def sprite(self, name, ox, oy, rot, color=(1, 1, 1, 1), dx=0.0, dy=0.0):
        u = self.at.uv[name]
        x, y = self.at.uv[name + "@origin"] if name + "@origin" in self.at.uv else (-u[4] / 2.0, -u[5] / 2.0)
        x, y = x + dx, y + dy
        c, s = rot
        pts = [(x, y), (x + u[4], y), (x + u[4], y + u[5]), (x, y + u[5])]
        pts = tuple((ox + px * c - py * s, oy + px * s + py * c) for px, py in pts)
        self.quad(pts, u, color)

    def text(self, x, y, px, txt, color=(1, 1, 1, 1)):
        for ch in txt:
            key = (px, ch)
            if key not in self.at.uv:
                continue
            u = self.at.uv[key]
            self.rect(x, y, 0, 0, u[4], u[5], color, name=key)
            x += self.at.adv[key]

    def instance(self, g, st, x0, y0):
        W = (1.0, 1.0, 1.0, 1.0)
        self.rect(x0, y0, 0, 0, g.w, g.h, (0, 0, 0, 1))
        cx, cy = x0 + g.cx, y0 + g.cy
        self.sprite("rose", cx, cy, _rot(-st["hdg"]))
        self.sprite("bug", cx, cy, _rot(st["bug"] - st["hdg"]), (0, 1, 1, 1))
        rot = _rot(st["crs"] - st["hdg"])
        R, nw = g.R, g.needle_w
        M = (1, 0, 1, 1)
        self.rect(cx, cy, -nw / 2, -R * 0.86, nw, R * 0.51, M, rot)
        self.rect(cx, cy, -nw / 2, R * 0.35, nw, R * 0.51, M, rot)
        self.sprite("arrow", cx, cy, rot, M)
        dx = st["cdi"] * R * 0.5
        self.rect(cx, cy, dx - nw / 2, -R * 0.30, nw, R * 0.60, M, rot)
        tf = st["tofrom"]
        trot = rot if tf > 0 else (-rot[0], -rot[1])
        self.sprite("tofrom", cx, cy, trot, M, dx=dx * tf, dy=-R * 0.2)
        for k in (-0.5, -0.25, 0.25, 0.5):
            self.sprite("dot", cx, cy, rot, W, dx=k * R)
        self.sprite("aircraft", cx, cy, (1.0, 0.0))
        self.sprite("lubber", cx, cy - g.R, (1.0, 0.0))
        lw = max(1.0, g.s * 0.004)
        for rect, ti, px, centred in readout_rects(g):
            rx, ry, rw, rh = x0 + rect.x(), y0 + rect.y(), rect.width(), rect.height()
            self.rect(rx - lw / 2, ry - lw / 2, 0, 0, rw + lw, rh + lw, W)
            self.rect(rx + lw / 2, ry + lw / 2, 0, 0, rw - lw, rh - lw, (0, 0, 0, 1))
            txt = st["texts"][ti]
            width = sum(self.at.adv.get((px, ch), 0.0) for ch in txt)
            tx = rx + (rw - width) / 2 if centred else rx + px * 0.3
            ty = ry + (rh - self.at.uv[(px, "0")][5]) / 2
            self.text(tx, ty, px, txt)

    def array(self):
        return np.asarray(self.v, dtype=np.float32)
