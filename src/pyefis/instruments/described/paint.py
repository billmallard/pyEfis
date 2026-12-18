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

"""Paint a display list with QPainter (INS9).

A switch over the seven op kinds of ``makerplane.display_list/1`` and nothing
else: every decision was made by ``evaluate.py``. Text is drawn as text with
``drawText`` (B8: never parsed as markup).
"""

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPen, QPolygonF


def colour(hex_):
    """``#rrggbb`` or ``#rrggbbaa``. Qt reads an 8-digit name as #aarrggbb,
    so the channels are set one by one."""
    h = hex_[1:]
    c = QColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    if len(h) == 8:
        c.setAlpha(int(h[6:8], 16))
    return c


def _pen_brush(p, body):
    if "stroke" in body:
        pen = QPen(colour(body["stroke"]))
        width = body.get("width", 1)
        pen.setWidthF(width)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        if body.get("dash") and width > 0:
            pen.setDashPattern([max(d / width, 0.01) for d in body["dash"]])
        p.setPen(pen)
    else:
        p.setPen(Qt.PenStyle.NoPen)
    if "fill" in body:
        p.setBrush(colour(body["fill"]))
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


def _text(p, b):
    font = QFont(b["font"])
    font.setPixelSize(max(1, round(b["size"])))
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
    "text": _text,
}


def unsupported(display_list):
    """What in ``display_list`` this painter cannot draw yet, or None.

    The format gained the ``curve`` op and gradient paint (INS13) before this
    painter draws them (INS14). The widget shows its placeholder for such a
    list rather than a partial drawing. Text ``weight`` is drawn normal until
    then."""
    for op in display_list["ops"]:
        (kind, body), = op.items()
        if kind not in PAINTERS:
            return f"the {kind!r} op ({body.get('from')})"
        for field in ("fill", "stroke"):
            if isinstance(body.get(field), dict):
                return f"a gradient {field} ({body.get('from')})"
    return None


def paint(p, display_list):
    """Draw ``display_list`` on the active QPainter ``p``, back to front."""
    p.setRenderHint(p.RenderHint.Antialiasing)
    for op in display_list["ops"]:
        (kind, body), = op.items()
        PAINTERS[kind](p, body)
