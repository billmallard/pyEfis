#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""INS12 throwaway prototype: convert an SVG face into description art elements.

EVIDENCE ONLY (AER-8331). Not product: the build item reimplements this with the
spec's rules and its own tests. It exists to measure real faces (element counts,
points per path, converted size) and to show what the proposed subset keeps,
refuses and changes.

    python3 svg2art.py face.svg -o face.art.json [--gradients keep|refuse]

Output: {canvas, art: [elements], refusals: [...], warnings: [...], stats}.
Coordinates are canvas units (the SVG viewBox), rounded to 0.01.
"""

import argparse
import colorsys
import json
import math
import re
import sys
import xml.etree.ElementTree as ET

SVG = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
DRAWN = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon",
         "text", "use"}
CONTAINERS = {"svg", "g", "a_never"}
IGNORED = {"defs", "title", "desc", "metadata", "linearGradient",
           "radialGradient", "stop", "namedview"}
# Each refused element names the rule the spec cites for it.
REFUSED_ELEMENTS = {
    "script": "B2", "foreignObject": "B4", "image": "B4", "style": "A1",
    "filter": "A2", "mask": "A2", "clipPath": "A2", "pattern": "A2",
    "marker": "A2", "symbol": "A2", "switch": "A2", "a": "B2",
    "textPath": "A3", "animate": "B1", "animateTransform": "B1",
    "animateMotion": "B1", "set": "B1", "feImage": "B4", "iframe": "B4",
    "video": "B4", "audio": "B4", "font": "B4", "font-face": "B4",
}
REFUSED_PROPS = {"filter": "A2", "mask": "A2", "clip-path": "A2",
                 "marker": "A2", "marker-start": "A2", "marker-mid": "A2",
                 "marker-end": "A2"}
SHIPPED_FONTS = ["DejaVu Sans Condensed", "DejaVu Sans", "DejaVu Sans Mono",
                 "B612", "Inter", "Roboto", "Open Sans"]
FONT_ALIASES = {
    "bitstream vera sans": "DejaVu Sans", "vera sans": "DejaVu Sans",
    "bitstream vera sans mono": "DejaVu Sans Mono",
    "sans-serif": None, "sans": None, "arial": None, "helvetica": None,
    "liberation sans": None, "nimbus sans l": None, "ubuntu": None,
    "freesans": None,
}
NAMED = {"black": "#000000", "white": "#ffffff", "red": "#ff0000",
         "green": "#008000", "lime": "#00ff00", "blue": "#0000ff",
         "yellow": "#ffff00", "orange": "#ffa500", "gray": "#808080",
         "grey": "#808080", "silver": "#c0c0c0", "darkgray": "#a9a9a9",
         "lightgray": "#d3d3d3", "maroon": "#800000", "navy": "#000080",
         "magenta": "#ff00ff", "cyan": "#00ffff", "brown": "#a52a2a",
         "gold": "#ffd700", "darkgreen": "#006400"}
INHERITED = {"fill", "stroke", "stroke-width", "fill-opacity",
             "stroke-opacity", "fill-rule", "stroke-linecap",
             "stroke-linejoin", "stroke-dasharray", "font-family",
             "font-size", "font-weight", "text-anchor", "visibility",
             "color", "font-style"}
PRESENTATION = INHERITED | {"opacity", "display", "stop-color",
                            "stop-opacity", "transform"} | set(REFUSED_PROPS)
NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"


def local(tag):
    return tag.split("}")[-1] if isinstance(tag, str) else ""


def ns(tag):
    return tag[1:].split("}")[0] if isinstance(tag, str) and tag[0] == "{" else SVG


def r2(v):
    v = math.floor(v * 100 + 0.5) / 100
    return 0.0 if v == 0 else v


def fmt(v):
    v = r2(v)
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


# ---------------------------------------------------------------- affine
def mul(a, b):
    """a then b? No: returns a*b, applying b first."""
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1],
            a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
            a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


I = (1, 0, 0, 1, 0, 0)


def ap(m, x, y):
    return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])


def parse_transform(s):
    m = I
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", s or ""):
        a = [float(v) for v in re.findall(NUM, args)]
        if name == "matrix":
            t = tuple(a)
        elif name == "translate":
            t = (1, 0, 0, 1, a[0], a[1] if len(a) > 1 else 0)
        elif name == "scale":
            t = (a[0], 0, 0, a[1] if len(a) > 1 else a[0], 0, 0)
        elif name == "rotate":
            c, s_ = math.cos(math.radians(a[0])), math.sin(math.radians(a[0]))
            t = (c, s_, -s_, c, 0, 0)
            if len(a) == 3:
                t = mul(mul((1, 0, 0, 1, a[1], a[2]), t),
                        (1, 0, 0, 1, -a[1], -a[2]))
        elif name == "skewX":
            t = (1, 0, math.tan(math.radians(a[0])), 1, 0, 0)
        elif name == "skewY":
            t = (1, math.tan(math.radians(a[0])), 0, 1, 0, 0)
        else:
            raise ValueError(f"transform {name}")
        m = mul(m, t)
    return m


def scale_of(m):
    return math.sqrt(abs(m[0] * m[3] - m[1] * m[2]))


def is_similarity(m, tol=1e-3):
    return (abs(m[0] - m[3]) < tol * max(1, abs(m[0]))
            and abs(m[1] + m[2]) < tol * max(1, abs(m[1])))


def rotation_deg(m):
    return math.degrees(math.atan2(m[1], m[0]))


# ---------------------------------------------------------------- path data
def tokens(d):
    for t in re.finditer(r"([MmLlHhVvCcSsQqTtAaZz])|(" + NUM + ")", d):
        yield t.group(1) or float(t.group(2))


def arc_flags(d):
    """Arc flags may be packed ("a1 1 0 011 1"): expand them first."""
    out, i = [], 0
    for m_ in re.finditer(r"[Aa][^MmLlHhVvCcSsQqTtAaZz]*", d):
        out.append(d[i:m_.start()])
        body = m_.group(0)
        nums = []
        rest = body[1:]
        pos = 0
        idx = 0
        while pos < len(rest):
            ch = rest[pos]
            if ch in " ,\t\n\r":
                pos += 1
                continue
            k = idx % 7
            if k in (3, 4):
                nums.append(rest[pos])
                pos += 1
            else:
                mm = re.match(NUM, rest[pos:])
                if not mm:
                    break
                nums.append(mm.group(0))
                pos += len(mm.group(0))
            idx += 1
        out.append(body[0] + " " + " ".join(nums) + " ")
        i = m_.end()
    out.append(d[i:])
    return "".join(out)


def arc_to_cubics(x1, y1, rx, ry, phi, fa, fs, x2, y2):
    """SVG endpoint arc to cubic Beziers (SVG 1.1 F.6.5)."""
    if rx == 0 or ry == 0:
        return [("L", x2, y2)]
    rx, ry = abs(rx), abs(ry)
    p = math.radians(phi)
    cp, sp = math.cos(p), math.sin(p)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p, y1p = cp * dx + sp * dy, -sp * dx + cp * dy
    lam = x1p ** 2 / rx ** 2 + y1p ** 2 / ry ** 2
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    co = math.sqrt(max(0, num / den)) if den else 0
    if fa == fs:
        co = -co
    cxp, cyp = co * rx * y1p / ry, -co * ry * x1p / rx
    cx = cp * cxp - sp * cyp + (x1 + x2) / 2
    cy = sp * cxp + cp * cyp + (y1 + y2) / 2

    def ang(ux, uy, vx, vy):
        a = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
        return a
    t1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dt = ang((x1p - cxp) / rx, (y1p - cyp) / ry,
             (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not fs and dt > 0:
        dt -= 2 * math.pi
    elif fs and dt < 0:
        dt += 2 * math.pi
    n = max(1, math.ceil(abs(dt) / (math.pi / 2) - 1e-9))
    d = dt / n
    k = 4 / 3 * math.tan(d / 4)
    out = []
    for i in range(n):
        a1, a2 = t1 + i * d, t1 + (i + 1) * d
        e1 = (math.cos(a1), math.sin(a1))
        e2 = (math.cos(a2), math.sin(a2))
        pts = [(e1[0] - k * e1[1], e1[1] + k * e1[0]),
               (e2[0] + k * e2[1], e2[1] - k * e2[0]), e2]
        seg = []
        for ux, uy in pts:
            X, Y = rx * ux, ry * uy
            seg += [cp * X - sp * Y + cx, sp * X + cp * Y + cy]
        out.append(("C", *seg))
    return out


def parse_path(d):
    """Absolute M/L/C/Q/Z segments in the SVG's user space."""
    toks = list(tokens(arc_flags(d)))
    segs, i, cmd = [], 0, None
    cx = cy = sx = sy = 0.0
    lc = lq = None

    def take(n):
        nonlocal i
        v = toks[i:i + n]
        if len(v) != n or any(isinstance(t, str) for t in v):
            raise ValueError("path: bad arguments")
        i += n
        return v
    while i < len(toks):
        if isinstance(toks[i], str):
            cmd = toks[i]
            i += 1
        elif cmd is None:
            raise ValueError("path: no command")
        rel = cmd.islower()
        C = cmd.upper()
        ox, oy = (cx, cy) if rel else (0, 0)
        if C == "Z":
            segs.append(("Z",))
            cx, cy = sx, sy
            lc = lq = None
            cmd = None
            continue
        if C == "M":
            x, y = take(2)
            cx, cy = x + ox, y + oy
            sx, sy = cx, cy
            segs.append(("M", cx, cy))
            cmd = "l" if rel else "L"
            lc = lq = None
        elif C == "L":
            x, y = take(2)
            cx, cy = x + ox, y + oy
            segs.append(("L", cx, cy))
            lc = lq = None
        elif C == "H":
            x, = take(1)
            cx = x + (cx if rel else 0)
            segs.append(("L", cx, cy))
            lc = lq = None
        elif C == "V":
            y, = take(1)
            cy = y + (cy if rel else 0)
            segs.append(("L", cx, cy))
            lc = lq = None
        elif C in "CS":
            if C == "C":
                x1, y1, x2, y2, x, y = take(6)
                x1, y1 = x1 + ox, y1 + oy
            else:
                x2, y2, x, y = take(4)
                x1, y1 = (2 * cx - lc[0], 2 * cy - lc[1]) if lc else (cx, cy)
            x2, y2, x, y = x2 + ox, y2 + oy, x + ox, y + oy
            segs.append(("C", x1, y1, x2, y2, x, y))
            lc, lq = (x2, y2), None
            cx, cy = x, y
        elif C in "QT":
            if C == "Q":
                x1, y1, x, y = take(4)
                x1, y1 = x1 + ox, y1 + oy
            else:
                x, y = take(2)
                x1, y1 = (2 * cx - lq[0], 2 * cy - lq[1]) if lq else (cx, cy)
            x, y = x + ox, y + oy
            segs.append(("Q", x1, y1, x, y))
            lq, lc = (x1, y1), None
            cx, cy = x, y
        elif C == "A":
            rx, ry, phi, fa, fs, x, y = take(7)
            x, y = x + ox, y + oy
            segs += arc_to_cubics(cx, cy, rx, ry, phi, int(fa), int(fs), x, y)
            cx, cy = x, y
            lc = lq = None
    return segs


def xform_segs(segs, m):
    out = []
    for s in segs:
        if s[0] == "Z":
            out.append(s)
            continue
        pts = []
        for k in range(1, len(s), 2):
            pts += ap(m, s[k], s[k + 1])
        out.append((s[0], *pts))
    return out


def segs_to_d(segs):
    return " ".join(s[0] + "".join(" " + fmt(v) for v in s[1:]) for s in segs)


def n_points(segs):
    return sum((len(s) - 1) // 2 for s in segs)


def ellipse_segs(cx, cy, rx, ry):
    k = 0.5522847498
    return [("M", cx + rx, cy),
            ("C", cx + rx, cy + k * ry, cx + k * rx, cy + ry, cx, cy + ry),
            ("C", cx - k * rx, cy + ry, cx - rx, cy + k * ry, cx - rx, cy),
            ("C", cx - rx, cy - k * ry, cx - k * rx, cy - ry, cx, cy - ry),
            ("C", cx + k * rx, cy - ry, cx + rx, cy - k * ry, cx + rx, cy),
            ("Z",)]


# ---------------------------------------------------------------- colour
def parse_colour(v, current="#000000"):
    v = (v or "").strip()
    if v in ("", "none", "transparent"):
        return None
    if v == "currentColor":
        return current
    if v.startswith("#"):
        h = v[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if re.fullmatch(r"[0-9a-fA-F]{6}", h):
            return "#" + h.lower()
    m = re.fullmatch(r"rgb\(\s*(\d+)%?\s*,\s*(\d+)%?\s*,\s*(\d+)%?\s*\)", v)
    if m:
        return "#" + "".join(f"{int(x):02x}" for x in m.groups())
    if v.lower() in NAMED:
        return NAMED[v.lower()]
    raise ValueError(f"colour {v!r}")


def red_or_amber(hex_):
    r, g, b = (int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    h *= 360
    return (h <= 50 or h >= 335) and s >= 0.5 and v >= 0.35


def with_alpha(hex_, a):
    a = max(0.0, min(1.0, a))
    return hex_ if a >= 0.999 else hex_ + f"{round(a * 255):02x}"


# ---------------------------------------------------------------- converter
class Converter:
    def __init__(self, root, gradients="keep"):
        self.root = root
        self.ids = {e.get("id"): e for e in root.iter() if e.get("id")}
        self.art, self.refusals, self.warnings = [], [], []
        self.gradients = gradients
        self.stats = {"source_elements": 0, "max_points": 0,
                      "points": 0, "gradients": 0, "texts": 0,
                      "red_amber": [], "group_opacity": 0}

    def refuse(self, rule, where, why):
        self.refusals.append({"rule": rule, "where": where, "why": why})

    def warn(self, where, why):
        self.warnings.append({"where": where, "why": why})

    def where(self, e):
        return f"<{local(e.tag)} id={e.get('id')!r}>"

    # ---- style
    def style_of(self, e):
        st = {}
        for k, v in e.attrib.items():
            if ns(k) == SVG and local(k) in PRESENTATION:
                st[local(k)] = v
        for decl in (e.get("style") or "").split(";"):
            if ":" in decl:
                k, v = (x.strip() for x in decl.split(":", 1))
                if k.startswith("-inkscape") or k.startswith("inkscape"):
                    continue
                st[k] = v
        return st

    def check_attrs(self, e):
        for k in e.attrib:
            if local(k).lower().startswith("on"):
                self.refuse("B2", self.where(e), f"event attribute {local(k)}")
            if local(k) == "href":
                v = e.get(k)
                if not v.startswith("#"):
                    self.refuse("B4", self.where(e), f"external reference {v[:40]}")
        if e.get("class"):
            self.refuse("A1", self.where(e), "class selector (CSS beyond presentation attributes)")

    # ---- walk
    def run(self):
        for e in self.root.iter():
            name = local(e.tag)
            if ns(e.tag) == SVG and name in REFUSED_ELEMENTS:
                referenced = name in ("filter", "mask", "clipPath", "pattern",
                                      "marker", "symbol")
                if not referenced:
                    self.refuse(REFUSED_ELEMENTS[name], self.where(e),
                                f"<{name}> is outside the subset")
        self.walk(self.root, I, {}, 1.0)
        return self

    def walk(self, e, m, inh, opacity):
        name = local(e.tag)
        if ns(e.tag) != SVG:
            return          # editor metadata (sodipodi, inkscape, rdf)
        if name in IGNORED:
            return
        if name in REFUSED_ELEMENTS:
            return          # reported in run(), or only drawn by reference
        self.check_attrs(e)
        st = self.style_of(e)
        for p, rule in REFUSED_PROPS.items():
            if st.get(p, "none") not in ("none", ""):
                self.refuse(rule, self.where(e), f"{p}: {st[p]}")
                return
        if st.get("display") == "none":
            return
        cur = {k: v for k, v in inh.items()}
        cur.update({k: v for k, v in st.items() if k in INHERITED})
        if "transform" in st:
            m = mul(m, parse_transform(st["transform"]))
        op = float(st.get("opacity", 1))
        if name in CONTAINERS or name == "svg":
            kids = [k for k in e if ns(k.tag) == SVG and local(k.tag) in DRAWN | {"g"}]
            if op < 0.999 and len(kids) > 1:
                self.stats["group_opacity"] += 1
                self.warn(self.where(e), "group opacity spread over its children")
            for k in e:
                self.walk(k, m, cur, opacity * op)
            return
        if name not in DRAWN:
            self.refuse("A1", self.where(e), f"<{name}> is outside the subset")
            return
        if cur.get("visibility") == "hidden":
            return
        self.stats["source_elements"] += 1
        try:
            getattr(self, "do_" + name)(e, m, cur, opacity * op)
        except ValueError as err:
            self.refuse("S1", self.where(e), str(err))

    def f(self, e, k, d=0.0):
        v = e.get(k)
        if v is None:
            return d
        mm = re.match(NUM, v.strip())
        if not mm:
            raise ValueError(f"{k}={v!r}")
        if v.strip().endswith("%"):
            raise ValueError(f"{k}: percentage units")
        return float(mm.group(0))

    # ---- paint
    def paint(self, e, cur, opacity, m):
        out = {}
        colour = parse_colour(cur.get("color", "#000000")) or "#000000"
        fill = cur.get("fill", "#000000")
        if fill.startswith("url("):
            g = self.gradient(fill, e, m, opacity * float(cur.get("fill-opacity", 1)))
            if g:
                out["fill"] = g
        else:
            c = parse_colour(fill, colour)
            if c:
                out["fill"] = with_alpha(c, opacity * float(cur.get("fill-opacity", 1)))
        stroke = cur.get("stroke", "none")
        if stroke.startswith("url("):
            g = self.gradient(stroke, e, m, opacity * float(cur.get("stroke-opacity", 1)))
            if g:
                out["stroke"] = g
        else:
            c = parse_colour(stroke, colour)
            if c:
                out["stroke"] = with_alpha(c, opacity * float(cur.get("stroke-opacity", 1)))
        if "stroke" in out:
            w = float(re.match(NUM, cur.get("stroke-width", "1")).group(0))
            out["width"] = r2(w * scale_of(m))
            if not is_similarity(m, 1e-2):
                self.warn(self.where(e), "stroke under a non-uniform scale: width averaged")
            cap = cur.get("stroke-linecap", "butt")
            join = cur.get("stroke-linejoin", "miter")
            if cap != "butt":
                out["cap"] = cap
            if join != "miter":
                out["join"] = join
            da = cur.get("stroke-dasharray", "none")
            if da not in ("none", ""):
                out["dash"] = [r2(float(x) * scale_of(m)) for x in re.findall(NUM, da)]
        if cur.get("fill-rule") == "evenodd" and "fill" in out:
            out["fill_rule"] = "evenodd"
        for k in ("fill", "stroke"):
            v = out.get(k)
            cols = [v] if isinstance(v, str) else (
                [s[1] for s in v["stops"]] if v else [])
            for c in cols:
                if red_or_amber(c[:7]):
                    self.stats["red_amber"].append(
                        {"where": self.where(e), "field": k, "colour": c})
        return out

    def gradient(self, ref, e, m, opacity):
        gid = ref[ref.index("#") + 1:ref.index(")")].strip().strip("'\"")
        g = self.ids.get(gid)
        if g is None:
            raise ValueError(f"gradient {gid} not found")
        if self.gradients == "refuse":
            self.refuse("A4", self.where(e), "gradient paint")
            return None
        # Resolve the href chain (Inkscape puts stops on one, geometry on another).
        chain, x = [], g
        while x is not None:
            chain.append(x)
            h = x.get(f"{{{XLINK}}}href") or x.get("href")
            x = self.ids.get(h[1:]) if h and h.startswith("#") else None
        stops = []
        for x in chain:
            ss = [s for s in x if local(s.tag) == "stop"]
            if ss:
                for s in ss:
                    st = self.style_of(s)
                    c = parse_colour(st.get("stop-color", "#000000")) or "#000000"
                    a = float(st.get("stop-opacity", 1)) * opacity
                    off = s.get("offset", "0")
                    off = float(off[:-1]) / 100 if off.endswith("%") else float(off)
                    stops.append([r2(off), with_alpha(c, a)])
                break

        def attr(k, d):
            for x in chain:
                if x.get(k) is not None:
                    return x.get(k)
            return d
        units = attr("gradientUnits", "objectBoundingBox")
        if units != "userSpaceOnUse":
            self.refuse("A4", self.where(e), "gradient in objectBoundingBox units")
            return None
        if attr("spreadMethod", "pad") != "pad":
            self.refuse("A4", self.where(e), "gradient spreadMethod")
            return None
        gm = mul(m, parse_transform(attr("gradientTransform", "")))
        self.stats["gradients"] += 1
        kind = local(chain[0].tag)
        if kind == "linearGradient":
            p1 = ap(gm, float(attr("x1", 0)), float(attr("y1", 0)))
            p2 = ap(gm, float(attr("x2", 1)), float(attr("y2", 0)))
            # Under a non-similarity the iso-lines turn: carry the matrix instead.
            body = {"linear": [r2(p1[0]), r2(p1[1]), r2(p2[0]), r2(p2[1])]}
            if not is_similarity(gm, 1e-2):
                body = {"linear": [float(attr("x1", 0)), float(attr("y1", 0)),
                                   float(attr("x2", 1)), float(attr("y2", 0))],
                        "matrix": [r2(v) if i > 3 else round(v, 5) for i, v in enumerate(gm)]}
        else:
            cx, cy, r = (float(attr(k, d)) for k, d in (("cx", .5), ("cy", .5), ("r", .5)))
            fx, fy = float(attr("fx", cx)), float(attr("fy", cy))
            if abs(fx - cx) > 1e-6 or abs(fy - cy) > 1e-6:
                self.warn(self.where(e), "radial focal point moved to the centre")
            body = {"radial": [r2(cx), r2(cy), r2(r)],
                    "matrix": [round(v, 5) if i < 4 else r2(v) for i, v in enumerate(gm)]}
        body["stops"] = stops
        return body

    def emit(self, kind, body):
        self.art.append({kind: body})

    def path_elem(self, e, segs, m, cur, opacity):
        segs = xform_segs(segs, m)
        p = self.paint(e, cur, opacity, m)
        if "fill" not in p and "stroke" not in p:
            return
        n = n_points(segs)
        self.stats["points"] += n
        self.stats["max_points"] = max(self.stats["max_points"], n)
        self.emit("path", {"d": segs_to_d(segs), **p})

    def do_path(self, e, m, cur, op):
        self.path_elem(e, parse_path(e.get("d", "")), m, cur, op)

    def do_rect(self, e, m, cur, op):
        x, y, w, h = (self.f(e, k) for k in ("x", "y", "width", "height"))
        rx, ry = self.f(e, "rx", None), self.f(e, "ry", None)
        rx = rx if rx is not None else (ry or 0)
        ry = ry if ry is not None else rx
        if is_similarity(m) and abs(rotation_deg(m)) < 1e-3 and rx == ry:
            p = self.paint(e, cur, op, m)
            if not p:
                return
            s = scale_of(m)
            x0, y0 = ap(m, x, y)
            body = {"x": r2(x0), "y": r2(y0), "w": r2(w * s), "h": r2(h * s)}
            if rx:
                body["rx"] = r2(rx * s)
            self.emit("rect", {**body, **p})
            return
        if rx or ry:
            k = 0.5522847498
            segs = [("M", x + rx, y), ("L", x + w - rx, y),
                    ("C", x + w - rx + k * rx, y, x + w, y + ry - k * ry, x + w, y + ry),
                    ("L", x + w, y + h - ry),
                    ("C", x + w, y + h - ry + k * ry, x + w - rx + k * rx, y + h, x + w - rx, y + h),
                    ("L", x + rx, y + h),
                    ("C", x + rx - k * rx, y + h, x, y + h - ry + k * ry, x, y + h - ry),
                    ("L", x, y + ry),
                    ("C", x, y + ry - k * ry, x + rx - k * rx, y, x + rx, y), ("Z",)]
        else:
            segs = [("M", x, y), ("L", x + w, y), ("L", x + w, y + h),
                    ("L", x, y + h), ("Z",)]
        self.path_elem(e, segs, m, cur, op)

    def do_circle(self, e, m, cur, op):
        cx, cy, r = (self.f(e, k) for k in ("cx", "cy", "r"))
        self._ellipse(e, m, cur, op, cx, cy, r, r)

    def do_ellipse(self, e, m, cur, op):
        cx, cy, rx, ry = (self.f(e, k) for k in ("cx", "cy", "rx", "ry"))
        self._ellipse(e, m, cur, op, cx, cy, rx, ry)

    def _ellipse(self, e, m, cur, op, cx, cy, rx, ry):
        if abs(rx - ry) < 1e-9 and is_similarity(m):
            p = self.paint(e, cur, op, m)
            if not p:
                return
            c = ap(m, cx, cy)
            self.emit("circle", {"cx": r2(c[0]), "cy": r2(c[1]),
                                 "r": r2(rx * scale_of(m)), **p})
            return
        self.path_elem(e, ellipse_segs(cx, cy, rx, ry), m, cur, op)

    def do_line(self, e, m, cur, op):
        segs = [("M", self.f(e, "x1"), self.f(e, "y1")),
                ("L", self.f(e, "x2"), self.f(e, "y2"))]
        self.path_elem(e, segs, m, cur, op)

    def _poly(self, e, m, cur, op, close):
        v = [float(x) for x in re.findall(NUM, e.get("points", ""))]
        segs = [("M" if i == 0 else "L", v[i * 2], v[i * 2 + 1])
                for i in range(len(v) // 2)]
        if close:
            segs.append(("Z",))
        self.path_elem(e, segs, m, cur, op)

    def do_polyline(self, e, m, cur, op):
        self._poly(e, m, cur, op, False)

    def do_polygon(self, e, m, cur, op):
        self._poly(e, m, cur, op, True)

    def do_use(self, e, m, cur, op):
        h = e.get(f"{{{XLINK}}}href") or e.get("href") or ""
        t = self.ids.get(h[1:])
        if t is None:
            raise ValueError(f"use of {h}")
        self.stats["source_elements"] -= 1
        m = mul(m, (1, 0, 0, 1, self.f(e, "x"), self.f(e, "y")))
        self.walk(t, m, cur, op)

    def font(self, e, fam):
        for f in (fam or "").split(","):
            f = f.strip().strip("'\"")
            for s in SHIPPED_FONTS:
                if f.lower() == s.lower():
                    return s
            if f.lower() in FONT_ALIASES:
                a = FONT_ALIASES[f.lower()]
                self.warn(self.where(e), f"font {f!r} drawn as {a or 'the instrument font'}")
                return a
        self.refuse("A3", self.where(e), f"font {fam!r} is not a shipped font")
        return False

    def do_text(self, e, m, cur, op):
        # One text element per line: the text's own run, then each tspan.
        runs = []
        if (e.text or "").strip():
            runs.append((e, e.text, cur))
        for t in e:
            if local(t.tag) != "tspan":
                self.refuse("A3", self.where(t), f"<{local(t.tag)}> in text")
                continue
            tc = dict(cur)
            tc.update({k: v for k, v in self.style_of(t).items() if k in INHERITED})
            txt = "".join(t.itertext())
            if txt.strip():
                runs.append((t, txt, tc))
        x0, y0 = self.f(e, "x"), self.f(e, "y")
        for el, txt, tc in runs:
            xs = re.findall(NUM, el.get("x") or "")
            if len(xs) > 1:
                self.refuse("A3", self.where(el), "per-glyph x positions")
                continue
            x = float(xs[0]) if xs else x0
            y = self.f(el, "y", y0) if el.get("y") else y0
            if not is_similarity(m) or abs(rotation_deg(m)) > 0.5:
                self.refuse("A3", self.where(el), "rotated or skewed text")
                continue
            if len(txt.strip()) > 32 or re.search(r"[<>&\x00-\x1f]", txt.strip()):
                self.refuse("B8", self.where(el), "text longer than 32 or with markup")
                continue
            fnt = self.font(el, tc.get("font-family", "sans-serif"))
            if fnt is False:
                continue
            size = float(re.match(NUM, tc.get("font-size", "16")).group(0))
            if tc.get("font-size", "").endswith("pt"):
                size *= 4 / 3
            p = self.paint(el, tc, op, m)
            if "fill" not in p or not isinstance(p["fill"], str):
                self.refuse("A3", self.where(el), "text without a flat fill")
                continue
            if tc.get("font-weight", "normal") in ("bold", "700", "800", "900", "bolder"):
                self.warn(self.where(el), "bold text drawn at normal weight")
                self.stats.setdefault("bold_texts", 0)
                self.stats["bold_texts"] += 1
            px, py = ap(m, x, y)
            body = {"x": r2(px), "y": r2(py), "text": txt.strip(),
                    "size": r2(size * scale_of(m)), "fill": p["fill"]}
            if fnt:
                body["font"] = fnt
            anchor = tc.get("text-anchor", "start")
            if anchor != "start":
                body["anchor"] = anchor
            self.stats["texts"] += 1
            self.emit("text", body)


def canvas_of(root):
    vb = root.get("viewBox")
    if vb:
        x, y, w, h = (float(v) for v in re.findall(NUM, vb))
        return w, h, (1, 0, 0, 1, -x, -y)
    units = {"px": 1, "": 1, "mm": 96 / 25.4, "cm": 96 / 2.54, "in": 96, "pt": 4 / 3}

    def dim(v):
        mm = re.fullmatch(r"\s*(" + NUM + r")\s*([a-z]*)\s*", v or "")
        if not mm or mm.group(2) not in units:
            raise ValueError(f"size {v!r}")
        return float(mm.group(1)) * units[mm.group(2)]
    return dim(root.get("width")), dim(root.get("height")), I


def convert(data, gradients="keep"):
    if b"<!ENTITY" in data or b"<!DOCTYPE svg [" in data:
        return {"refusals": [{"rule": "B5", "where": "prolog", "why": "DTD entities"}]}
    root = ET.fromstring(data)
    w, h, m0 = canvas_of(root)
    conv = Converter(root, gradients)
    # viewBox to canvas: a uniform map, since the canvas is the viewBox.
    conv.walk_root = True
    for e in root.iter():
        pass
    conv.root = root
    # run() walks from the root with the viewBox offset applied.
    for el in root.iter():
        name = local(el.tag)
        if ns(el.tag) == SVG and name in REFUSED_ELEMENTS and name not in (
                "filter", "mask", "clipPath", "pattern", "marker", "symbol"):
            conv.refuse(REFUSED_ELEMENTS[name], conv.where(el),
                        f"<{name}> is outside the subset")
    conv.walk(root, m0, {}, 1.0)
    st = conv.stats
    st["art_elements"] = len(conv.art)
    out = {"canvas": {"width": r2(w), "height": r2(h)}, "art": conv.art,
           "refusals": conv.refusals, "warnings": conv.warnings, "stats": st}
    return out


def main(argv=None):
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("svg")
    ap_.add_argument("-o", "--output")
    ap_.add_argument("--gradients", default="keep", choices=["keep", "refuse"])
    a = ap_.parse_args(argv)
    with open(a.svg, "rb") as fh:
        res = convert(fh.read(), a.gradients)
    txt = json.dumps(res, indent=1)
    if a.output:
        with open(a.output, "w") as fh:
            fh.write(txt)
    st = res.get("stats", {})
    print(f"{a.svg}: art={st.get('art_elements')} refusals={len(res['refusals'])} "
          f"warnings={len(res.get('warnings', []))} max_points={st.get('max_points')}")
    return 1 if res["refusals"] else 0


if __name__ == "__main__":
    sys.exit(main())
