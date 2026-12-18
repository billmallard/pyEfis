#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""INS12 throwaway prototype: paint converted art (EVIDENCE ONLY, AER-8331).

    render_art.py face.art.json --qt out.png --svg out.svg --span 400x400

--qt paints with QPainter, the way the pyEfis painter would (path op, linear
and radial gradients with a matrix). --svg writes the same ops as SVG nodes,
the way the configurator twin would; render that in a browser to compare.
"""

import argparse
import json
import re
import sys

DEFAULT_FONT = "DejaVu Sans Condensed"


def segs(d):
    toks = re.findall(r"[MLCQZ]|-?[0-9.]+", d)
    out, i = [], 0
    n = {"M": 2, "L": 2, "C": 6, "Q": 4, "Z": 0}
    while i < len(toks):
        c = toks[i]
        k = n[c]
        out.append((c, [float(v) for v in toks[i + 1:i + 1 + k]]))
        i += 1 + k
    return out


def fit(canvas, w, h):
    cw, ch = canvas["width"], canvas["height"]
    s = min(w / cw, h / ch)
    return s, (w - cw * s) / 2, (h - ch * s) / 2


# ------------------------------------------------------------------ QPainter
def paint_qt(art, canvas, w, h, out, background="#000000"):
    from PyQt6.QtCore import QPointF, Qt
    from PyQt6.QtGui import (QBrush, QColor, QFont, QFontMetricsF,
                             QGuiApplication, QImage, QLinearGradient,
                             QPainter, QPainterPath, QPen, QRadialGradient,
                             QTransform)
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])

    def col(hx):
        c = QColor(int(hx[1:3], 16), int(hx[3:5], 16), int(hx[5:7], 16))
        if len(hx) == 9:
            c.setAlpha(int(hx[7:9], 16))
        return c

    def brush(v):
        if isinstance(v, str):
            return QBrush(col(v))
        if "linear" in v:
            g = QLinearGradient(*v["linear"])
        else:
            cx, cy, r = v["radial"]
            g = QRadialGradient(cx, cy, r)
        for off, c in v["stops"]:
            g.setColorAt(min(max(off, 0), 1), col(c))
        g.setSpread(g.Spread.PadSpread)
        b = QBrush(g)
        if "matrix" in v:
            a, b_, c_, d, e, f = v["matrix"]
            b.setTransform(QTransform(a, b_, c_, d, e, f))
        return b

    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(background))
    p = QPainter(img)
    paint_onto(p, art, canvas, w, h)
    p.end()
    img.save(out)
    del app


def paint_onto(p, art, canvas, w, h):
    from PyQt6.QtCore import QPointF, Qt
    from PyQt6.QtGui import (QBrush, QColor, QFont, QFontMetricsF,
                             QLinearGradient, QPainter, QPainterPath, QPen,
                             QRadialGradient, QTransform)

    def col(hx):
        c = QColor(int(hx[1:3], 16), int(hx[3:5], 16), int(hx[5:7], 16))
        if len(hx) == 9:
            c.setAlpha(int(hx[7:9], 16))
        return c

    def brush(v):
        if isinstance(v, str):
            return QBrush(col(v))
        if "linear" in v:
            g = QLinearGradient(*v["linear"])
        else:
            cx, cy, r = v["radial"]
            g = QRadialGradient(cx, cy, r)
        for off, c in v["stops"]:
            g.setColorAt(min(max(off, 0), 1), col(c))
        g.setSpread(g.Spread.PadSpread)
        b = QBrush(g)
        if "matrix" in v:
            a, b_, c_, d, e, f = v["matrix"]
            b.setTransform(QTransform(a, b_, c_, d, e, f))
        return b

    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s, ox, oy = fit(canvas, w, h)
    p.setTransform(QTransform(s, 0, 0, s, ox, oy))
    caps = {"butt": Qt.PenCapStyle.FlatCap, "round": Qt.PenCapStyle.RoundCap,
            "square": Qt.PenCapStyle.SquareCap}
    joins = {"miter": Qt.PenJoinStyle.SvgMiterJoin,
             "round": Qt.PenJoinStyle.RoundJoin,
             "bevel": Qt.PenJoinStyle.BevelJoin}
    for el in art:
        (kind, b), = el.items()
        if kind == "text":
            f = QFont(b.get("font", DEFAULT_FONT))
            f.setPixelSize(max(1, round(b["size"] * s)))
            p.save()
            p.resetTransform()
            p.setFont(f)
            p.setPen(col(b["fill"]))
            adv = QFontMetricsF(f).horizontalAdvance(b["text"])
            x = b["x"] * s + ox - {"start": 0, "middle": adv / 2, "end": adv}[
                b.get("anchor", "start")]
            p.drawText(QPointF(x, b["y"] * s + oy), b["text"])
            p.restore()
            continue
        path = QPainterPath()
        if kind == "path":
            for c, v in segs(b["d"]):
                if c == "M":
                    path.moveTo(*v)
                elif c == "L":
                    path.lineTo(*v)
                elif c == "C":
                    path.cubicTo(*v)
                elif c == "Q":
                    path.quadTo(*v)
                else:
                    path.closeSubpath()
            path.setFillRule(Qt.FillRule.OddEvenFill if b.get("fill_rule") == "evenodd"
                             else Qt.FillRule.WindingFill)
        elif kind == "circle":
            path.addEllipse(QPointF(b["cx"], b["cy"]), b["r"], b["r"])
        elif kind == "rect":
            if b.get("rx"):
                path.addRoundedRect(b["x"], b["y"], b["w"], b["h"], b["rx"], b["rx"])
            else:
                path.addRect(b["x"], b["y"], b["w"], b["h"])
        if "stroke" in b:
            pen = QPen(brush(b["stroke"]), b.get("width", 1))
            pen.setCapStyle(caps[b.get("cap", "butt")])
            pen.setJoinStyle(joins[b.get("join", "miter")])
            pen.setMiterLimit(4)
            if b.get("dash"):
                wd = max(b.get("width", 1), 1e-6)
                pen.setDashPattern([max(x / wd, 0.01) for x in b["dash"]])
            p.setPen(pen)
        else:
            p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(brush(b["fill"]) if "fill" in b else Qt.BrushStyle.NoBrush)
        p.drawPath(path)


# ------------------------------------------------------------------ SVG nodes
def write_svg(art, canvas, w, h, out, background="#000000"):
    defs, body = [], []
    s, ox, oy = fit(canvas, w, h)

    def paint(v, key):
        if isinstance(v, str):
            if len(v) == 9:
                return f'{key}="{v[:7]}" {key}-opacity="{int(v[7:], 16) / 255:.4f}"'
            return f'{key}="{v}"'
        gid = f"g{len(defs)}"
        stops = "".join(
            f'<stop offset="{o}" stop-color="{c[:7]}" stop-opacity="'
            f'{(int(c[7:], 16) / 255 if len(c) == 9 else 1):.4f}"/>'
            for o, c in v["stops"])
        tf = (f' gradientTransform="matrix({" ".join(str(x) for x in v["matrix"])})"'
              if "matrix" in v else "")
        if "linear" in v:
            x1, y1, x2, y2 = v["linear"]
            defs.append(f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" '
                        f'x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}"{tf}>{stops}</linearGradient>')
        else:
            cx, cy, r = v["radial"]
            defs.append(f'<radialGradient id="{gid}" gradientUnits="userSpaceOnUse" '
                        f'cx="{cx}" cy="{cy}" r="{r}"{tf}>{stops}</radialGradient>')
        return f'{key}="url(#{gid})"'

    for el in art:
        (kind, b), = el.items()
        if kind == "text":
            anchor = b.get("anchor", "start")
            body.append(
                f'<text x="{b["x"]}" y="{b["y"]}" font-family="{b.get("font", DEFAULT_FONT)}" '
                f'font-size="{b["size"]}" text-anchor="{anchor}" {paint(b["fill"], "fill")}>'
                f'{b["text"]}</text>')
            continue
        attrs = [paint(b["fill"], "fill") if "fill" in b else 'fill="none"']
        if "stroke" in b:
            attrs.append(paint(b["stroke"], "stroke"))
            attrs.append(f'stroke-width="{b.get("width", 1)}"')
            attrs.append(f'stroke-linecap="{b.get("cap", "butt")}"')
            attrs.append(f'stroke-linejoin="{b.get("join", "miter")}"')
            if b.get("dash"):
                attrs.append(f'stroke-dasharray="{" ".join(map(str, b["dash"]))}"')
        a = " ".join(attrs)
        if kind == "path":
            fr = ' fill-rule="evenodd"' if b.get("fill_rule") == "evenodd" else ""
            body.append(f'<path d="{b["d"]}"{fr} {a}/>')
        elif kind == "circle":
            body.append(f'<circle cx="{b["cx"]}" cy="{b["cy"]}" r="{b["r"]}" {a}/>')
        elif kind == "rect":
            rx = f' rx="{b["rx"]}"' if b.get("rx") else ""
            body.append(f'<rect x="{b["x"]}" y="{b["y"]}" width="{b["w"]}" '
                        f'height="{b["h"]}"{rx} {a}/>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}">'
           f'<rect width="{w}" height="{h}" fill="{background}"/>'
           f'<defs>{"".join(defs)}</defs>'
           f'<g transform="matrix({s} 0 0 {s} {ox} {oy})">{"".join(body)}</g></svg>')
    with open(out, "w") as fh:
        fh.write(svg)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("art")
    ap.add_argument("--qt")
    ap.add_argument("--svg")
    ap.add_argument("--span", default="400x400")
    ap.add_argument("--bg", default="#000000")
    a = ap.parse_args(argv)
    d = json.load(open(a.art))
    w, h = (int(v) for v in a.span.split("x"))
    if a.qt:
        paint_qt(d["art"], d["canvas"], w, h, a.qt, a.bg)
    if a.svg:
        write_svg(d["art"], d["canvas"], w, h, a.svg, a.bg)


if __name__ == "__main__":
    main()
