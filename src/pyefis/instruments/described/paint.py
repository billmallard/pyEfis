#  Copyright (c) 2026 Bill Mallard
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA 02111-1307, USA.

"""Paint a display list with QPainter (INS9, INS14).

A switch over the eight op kinds of ``makerplane.display_list/1`` and nothing
else: every decision was made by ``evaluate.py``. Text is drawn as text with
``drawText`` (B8: never parsed as markup). A paint is a colour or a gradient
(docs/instrument_art_spec.md section 3.3).
"""

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (QBrush, QColor, QFont, QFontMetricsF,
                         QLinearGradient, QPainter, QPainterPath, QPen,
                         QPolygonF, QRadialGradient, QTransform)

from pyefis.editor.instrument_description import MIN_DASH

CAPS = {"butt": Qt.PenCapStyle.FlatCap, "round": Qt.PenCapStyle.RoundCap,
        "square": Qt.PenCapStyle.SquareCap}
# SVG's miter join: a miter past the limit becomes a bevel (Qt's MiterJoin
# would clip it instead). The limit is SVG's default, 4.
JOINS = {"miter": Qt.PenJoinStyle.SvgMiterJoin,
         "round": Qt.PenJoinStyle.RoundJoin,
         "bevel": Qt.PenJoinStyle.BevelJoin}
MITER_LIMIT = 4

# Qt keeps one stop per offset, so two equal offsets (a hard edge, as in SVG)
# would lose the first colour. The later stop moves this far along instead,
# well under one entry of Qt's 1024-entry gradient table.
STOP_EPSILON = 1e-6

# A curve's ``d``: each command letter and the coordinate pairs it takes.
CURVE_COMMANDS = {"M": 1, "L": 1, "C": 3, "Q": 2, "Z": 0}


def colour(hex_):
    """``#rrggbb`` or ``#rrggbbaa``. Qt reads an 8-digit name as #aarrggbb,
    so the channels are set one by one."""
    h = hex_[1:]
    c = QColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    if len(h) == 8:
        c.setAlpha(int(h[6:8], 16))
    return c


def stop_offsets(offsets):
    """The offsets Qt is given: ascending, each distinct. An offset equal to
    the one before moves ``STOP_EPSILON`` past it; at 1 the earlier ones move
    back instead, so the last colour still holds from 1 on."""
    out = []
    for off in offsets:
        out.append(off if not out or off > out[-1] else out[-1] + STOP_EPSILON)
    for i in range(len(out) - 1, -1, -1):
        cap = 1.0 if i == len(out) - 1 else out[i + 1] - STOP_EPSILON
        out[i] = max(0.0, min(out[i], cap))
    return out


def brush(paint_):
    """A display-list paint: a colour, or a gradient object in span pixels
    (``linear`` or ``radial``, an optional ``matrix`` in SVG's order, the
    ``stops``), pad spread, the focal point at the centre."""
    if isinstance(paint_, str):
        return QBrush(colour(paint_))
    if "linear" in paint_:
        g = QLinearGradient(*paint_["linear"])
    else:
        cx, cy, r = paint_["radial"]
        g = QRadialGradient(cx, cy, r)
    g.setSpread(QLinearGradient.Spread.PadSpread)
    offsets = stop_offsets([off for off, _c in paint_["stops"]])
    g.setStops([(off, colour(c))
                for off, (_o, c) in zip(offsets, paint_["stops"])])
    b = QBrush(g)
    if "matrix" in paint_:
        # SVG's [a b c d e f]: x' = a x + c y + e, y' = b x + d y + f, which
        # is QTransform's (m11, m12, m21, m22, dx, dy) in the same order.
        b.setTransform(QTransform(*paint_["matrix"]))
    return b


def _pen_brush(p, body, cap=Qt.PenCapStyle.FlatCap, join=None):
    width = body.get("width", 1)
    # A width of 0 draws no outline, as in SVG; Qt would draw a 1 px line.
    if "stroke" in body and width > 0:
        pen = QPen(brush(body["stroke"]), width)
        pen.setCapStyle(cap)
        if join is not None:
            pen.setJoinStyle(join)
            pen.setMiterLimit(MITER_LIMIT)
        if body.get("dash"):
            pen.setDashPattern([max(d / width, MIN_DASH)
                                for d in body["dash"]])
        p.setPen(pen)
    else:
        p.setPen(Qt.PenStyle.NoPen)
    if "fill" in body:
        p.setBrush(brush(body["fill"]))
    else:
        p.setBrush(Qt.BrushStyle.NoBrush)


def _polygon(points):
    return QPolygonF([QPointF(x, y) for x, y in points])


def _circle(p, b):
    _pen_brush(p, b)
    p.drawEllipse(QPointF(b["cx"], b["cy"]), b["r"], b["r"])


def _rect(p, b):
    _pen_brush(p, b)
    r = QRectF(b["x"], b["y"], b["w"], b["h"])
    if b.get("rx"):
        p.drawRoundedRect(r, b["rx"], b["rx"])
    else:
        p.drawRect(r)


def _line(p, b):
    _pen_brush(p, b)
    p.drawLine(QPointF(b["x1"], b["y1"]), QPointF(b["x2"], b["y2"]))


def _polyline(p, b):
    _pen_brush(p, {k: v for k, v in b.items() if k != "fill"})
    p.drawPolyline(_polygon(b["points"]))


def _polygon_op(p, b):
    _pen_brush(p, b)
    p.drawPolygon(_polygon(b["points"]))


def _arc(p, b):
    # Display-list angles are degrees clockwise from 12 o'clock; Qt's are
    # sixteenths of a degree counter-clockwise from 3 o'clock.
    _pen_brush(p, {k: v for k, v in b.items() if k != "fill"})
    r = b["r"]
    p.drawArc(QRectF(b["cx"] - r, b["cy"] - r, 2 * r, 2 * r),
              round((90 - b["start"]) * 16), round(-b["sweep"] * 16))


def curve_path(d, fill_rule="nonzero"):
    """``d`` in the closed grammar (M, L, C, Q, Z, absolute, single spaces)
    as a QPainterPath. Nothing in it is evaluated (B1)."""
    path = QPainterPath()
    toks = d.split(" ")
    i = 0
    while i < len(toks):
        cmd = toks[i]
        n = 2 * CURVE_COMMANDS[cmd]
        v = [float(t) for t in toks[i + 1:i + 1 + n]]
        i += 1 + n
        if cmd == "M":
            path.moveTo(*v)
        elif cmd == "L":
            path.lineTo(*v)
        elif cmd == "C":
            path.cubicTo(*v)
        elif cmd == "Q":
            path.quadTo(*v)
        else:
            path.closeSubpath()
    path.setFillRule(Qt.FillRule.OddEvenFill if fill_rule == "evenodd"
                     else Qt.FillRule.WindingFill)
    return path


def _curve(p, b):
    _pen_brush(p, b, CAPS[b.get("cap", "butt")], JOINS[b.get("join", "miter")])
    p.drawPath(curve_path(b["d"], b.get("fill_rule", "nonzero")))


def _text(p, b):
    font = QFont(b["font"])
    font.setPixelSize(max(1, round(b["size"])))
    font.setBold(b.get("weight") == "bold")
    p.setFont(font)
    p.setPen(colour(b["fill"]))
    advance = QFontMetricsF(font).horizontalAdvance(b["text"])
    x = b["x"] - {"start": 0, "middle": advance / 2, "end": advance}[
        b["anchor"]]
    p.drawText(QPointF(x, b["y"]), b["text"])


PAINTERS = {
    "circle": _circle,
    "rect": _rect,
    "line": _line,
    "polyline": _polyline,
    "polygon": _polygon_op,
    "arc": _arc,
    "curve": _curve,
    "text": _text,
}


def unsupported(display_list):
    """The first op in ``display_list`` this painter has no case for, or
    None. A newer format's op kind reaches here only from a newer evaluator;
    the widget shows its placeholder for it rather than a partial drawing."""
    for op in display_list["ops"]:
        (kind, body), = op.items()
        if kind not in PAINTERS:
            return f"the {kind!r} op ({body.get('from')})"
    return None


def paint_ops(p, ops):
    """Draw ``ops`` on the active QPainter ``p``, back to front."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    for op in ops:
        (kind, body), = op.items()
        PAINTERS[kind](p, body)


def paint(p, display_list):
    """Draw ``display_list`` on the active QPainter ``p``, back to front."""
    paint_ops(p, display_list["ops"])
