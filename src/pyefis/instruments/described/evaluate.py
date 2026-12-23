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

"""Evaluate an instrument description into a display list (INS9).

``evaluate(doc, options, state, span)`` turns a validated
``makerplane.instrument/1`` description, the instance's options and the bus
state of each input into a ``makerplane.display_list/1``: resolved primitives
in span pixels, back to front. It is pure and deterministic, with no Qt, so the
configurator's evaluator (INS10) can be held to the same corpus
(``conformance/instrument_description/cases/``).

Every rule lives here: the scale mapping, band placement, B6's colours and the
family's quality look (``docs/instrument_description_spec.md`` sections 6 and
7). The painter (``paint.py``) only draws what this returns.

The arithmetic is written so a second implementation can repeat it exactly:
rounding is ``floor(x * 100 + 0.5) / 100``, numbers are formatted as
JavaScript's ``toFixed`` formats them (``format_number``), and nothing depends
on font metrics.
"""

import math
import re
from decimal import ROUND_HALF_UP, Decimal

from pyefis.editor.instrument_description import (
    BAND, BOX_HEIGHT, BOX_PAD, CHAR_ADVANCE, CURVE_COMMAND_POINTS,
    GRADIENT_PREFIX, MAX_MARKS, RED_AMBER_TOKENS, STATIC_KINDS, frame_run,
    is_red_or_amber)
from pyefis.screens import color_tokens

DISPLAY_LIST_FORMAT = "makerplane.display_list/1"
DEFAULT_FONT = "DejaVu Sans Condensed"

# At most MAX_MARKS ticks or labels per element, whatever the key's range, and
# this many ops in all, so a bad aux range cannot make a paint unbounded (B5 at
# run time). MAX_MARKS lives with the validator, whose drawing cost counts it.
MAX_OPS = 4096

# The fail and old look's dim for the limit bands: the band colour at this
# alpha (spec section 6, "the exact dim is fixed by INS9's first corpus cases").
DIM_ALPHA = "66"
FAIL_TEXT = "XXX"

# Text geometry without font metrics, in units of the text's size. A boxed
# text's frame is estimated from an average advance (CHAR_ADVANCE, with
# BOX_PAD and BOX_HEIGHT, from the validator, whose drawing cost counts the
# frame); a tick label is dropped by 0.35 em so its digits centre on the
# placement point.
BOX_ASCENT = 0.9
LABEL_DROP = 0.35

_HEX = re.compile(r"#[0-9a-fA-F]{6}")
_ART_HEX = re.compile(r"#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?")

# A curve's `d` in span pixels keeps the description's grammar: no number past
# five integer digits (docs/instrument_art_spec.md section 4).
MAX_D_NUMBER = 99999.99


class EvaluationLimit(Exception):
    """The display list would pass MAX_OPS. The widget shows its placeholder
    rather than a partial drawing."""


def rnd(x):
    """Round to 0.01 px, half up, with no negative zero."""
    v = math.floor(x * 100 + 0.5) / 100
    return 0.0 if v == 0 else v


def rnd5(x):
    """Round to 0.00001, half up, with no negative zero: a gradient
    matrix's linear entries."""
    v = math.floor(x * 100000 + 0.5) / 100000
    return 0.0 if v == 0 else v


def d_number(v):
    """A rounded span coordinate as written in a curve's ``d``: two decimals
    (``toFixed(2)``), then trailing zeros and a bare point dropped."""
    if abs(v) > MAX_D_NUMBER:
        raise EvaluationLimit(f"a curve point at {v} px is past "
                              f"{MAX_D_NUMBER}")
    return f"{v:.2f}".rstrip("0").rstrip(".")


def format_number(v, decimals=0, int_digits=1):
    """``v`` with ``decimals`` digits after the point, the integer part
    zero-padded so the whole is ``int_digits`` digits plus the point and
    decimals wide. A minus sign counts in that width, as in value_text's digit
    mask (``-05`` for ``000``); a value that rounds to zero has no sign.

    Rounding is JavaScript's ``toFixed``: the exact binary value of ``v`` to
    the nearest, ties away from zero. So 62.55 (stored as 62.5499...) is
    ``62.5``, as Python's own format gives, and 2.5 is ``3``."""
    q = Decimal(v).quantize(Decimal(1).scaleb(-decimals), ROUND_HALF_UP)
    if q == 0:
        q = abs(q)
    sign = "-" if q < 0 else ""
    text = f"{abs(q):f}"
    width = int_digits + (1 + decimals if decimals else 0)
    return sign + text.rjust(width - len(sign), "0")


def mask_format(mask, decimals=None):
    """``(int_digits, decimals)`` from a readout's digit mask; a readout's own
    ``decimals`` overrides the mask's."""
    whole, _, frac = mask.partition(".")
    return len(whole), (len(frac) if decimals is None else decimals)


# --------------------------------------------------------------------------
# State
# --------------------------------------------------------------------------

_AUX = ("Min", "Max", "lowWarn", "lowAlarm", "highWarn", "highAlarm")


def _number(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if math.isnan(v) or math.isinf(v):
        return None
    return float(v)


def input_state(state, name):
    """One input's state, normalised. An input missing from ``state`` is
    failed: the display has nothing to draw it from."""
    s = state.get(name) if isinstance(state, dict) else None
    if not isinstance(s, dict):
        return {"value": None, "old": False, "bad": False, "fail": True,
                "annunciate": False, "aux": {k: None for k in _AUX}}
    aux = s.get("aux") if isinstance(s.get("aux"), dict) else {}
    return {"value": _number(s.get("value")),
            "old": s.get("old") is True, "bad": s.get("bad") is True,
            "fail": s.get("fail") is True,
            "annunciate": s.get("annunciate") is True,
            "aux": {k: _number(aux.get(k)) for k in _AUX}}


def _lost(st):
    # Fail and old draw the same (spec section 6).
    return st["fail"] or st["old"]


# --------------------------------------------------------------------------
# Colours
# --------------------------------------------------------------------------

class _Colours:
    """Resolves a colour field to lower-case hex, or None (draw nothing).

    Outside ``on_fail``, red and amber come only from the key (B6). The file
    was checked statically; at run time an instance option or a theme token
    can still name a red, so a red or amber that the file did not get from
    ``state.*`` falls back to the file's default (an option) or the token's
    built-in value (a theme)."""

    def __init__(self, doc, options, theme):
        self.theme = theme or {}
        self.options = options
        self.decl = {o["name"]: o for o in doc.get("options") or []
                     if o.get("kind") == "color"}

    def _token(self, token, guarded):
        value = color_tokens.resolve(token, self.theme)
        if value is None or not _HEX.fullmatch(str(value)):
            value = color_tokens.default_value(token)
        if value is None:
            return None
        if guarded and token not in RED_AMBER_TOKENS \
                and is_red_or_amber(value):
            value = color_tokens.default_value(token)
        return value.lower() if value else None

    def _literal(self, value, guarded):
        if isinstance(value, str) and _HEX.fullmatch(value):
            if guarded and is_red_or_amber(value):
                return None
            return value.lower()
        if color_tokens.is_token(value):
            if guarded and value in RED_AMBER_TOKENS:
                return None
            return self._token(value, guarded)
        return None

    def resolve(self, value, layer):
        if value is None:
            return None
        guarded = layer != "on_fail"
        if value in self.decl:
            chosen = self.options.get(value)
            out = self._literal(chosen, guarded) if chosen is not None \
                else None
            if out is None:
                out = self._literal(self.decl[value].get("default"), guarded)
            return out
        return self._literal(value, guarded)

    def state(self, token):
        """A token the family itself chooses (the band colours, the fail
        look). ``state.*`` is theme-immutable; ``ink.primary`` follows the
        theme unless the theme makes it red or amber."""
        return self._token(token, True)


def instance_option_problems(doc, options):
    """Instance options the evaluator will not use, as messages for the log:
    a colour that is not a token or ``#rrggbb``, or a red or amber colour on an
    option the file uses outside ``on_fail``."""
    problems = []
    decl = {o["name"]: o for o in doc.get("options") or []}
    used_guarded = set()
    for _path, _kind, body, layer, _m in _walk(doc):
        if layer == "on_fail":
            continue
        for field in ("fill", "stroke"):
            if isinstance(body.get(field), str):
                used_guarded.add(body[field])
    for name, value in (options or {}).items():
        o = decl.get(name)
        if o is None or o.get("kind") != "color" or value == o.get("default"):
            continue
        hexed = isinstance(value, str) and _HEX.fullmatch(value)
        if not hexed and not color_tokens.is_token(value):
            problems.append(f"option {name!r}: {value!r} is not a colour "
                            f"token or #rrggbb; using the file's default")
        elif name in used_guarded and (
                value in RED_AMBER_TOKENS or (hexed and is_red_or_amber(value))):
            problems.append(f"option {name!r}: {value} is red or amber; outside "
                            f"on_fail those come only from the key (B6), so the "
                            f"file's default is used")
    return problems


# --------------------------------------------------------------------------
# Geometry
# --------------------------------------------------------------------------

def _compose(m, g):
    a, b, c, d, e, f = m
    ga, gb, gc, gd, ge, gf = g
    return (a * ga + b * gd, a * gb + b * ge, a * gc + b * gf + c,
            d * ga + e * gd, d * gb + e * ge, d * gc + e * gf + f)


class _Frame:
    """Canvas units to span pixels: the canvas scaled uniformly and centred,
    then any group's translate and rotate."""

    def __init__(self, m, scale, rotation):
        self.m = m
        self.scale = scale
        self.rotation = rotation

    def pt(self, x, y):
        a, b, c, d, e, f = self.m
        return [rnd(a * x + b * y + c), rnd(d * x + e * y + f)]

    def len(self, v):
        return rnd(v * self.scale)

    def group(self, body):
        tx, ty = body.get("translate") or (0, 0)
        rot = body.get("rotate", 0)
        r = math.radians(rot)
        g = (math.cos(r), -math.sin(r), tx, math.sin(r), math.cos(r), ty)
        return _Frame(_compose(self.m, g), self.scale, self.rotation + rot)


def _polar(cx, cy, r, deg):
    # Degrees clockwise from 12 o'clock, y down.
    a = math.radians(deg)
    return cx + r * math.sin(a), cy - r * math.cos(a)


def _rotate(x, y, deg):
    a = math.radians(deg)
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)


class _Scale:
    """The family's one value mapping (spec section 2, Scale)."""

    def __init__(self, doc, aux):
        sc = doc["scale"]
        self.clamp = sc.get("clamp") is True
        ends = []
        for end in (sc["range"]["from"], sc["range"]["to"]):
            ends.append(aux[end[len("aux."):]] if isinstance(end, str) else
                        float(end))
        self.frm, self.to = ends
        self.ok = None not in ends and self.frm != self.to
        if not self.ok:
            return
        self.lo, self.hi = min(ends), max(ends)
        # INS17: [value, fraction] breakpoints, or None for the linear map.
        self.points = [(float(v), float(f)) for v, f in sc["points"]] \
            if "points" in sc else None
        if "angle" in sc:
            ang = sc["angle"]
            self.kind = "angle"
            self.start, self.sweep = ang["start"], ang["sweep"]
            c = ang.get("center") or {"x": doc["canvas"]["width"] / 2,
                                      "y": doc["canvas"]["height"] / 2}
            self.cx, self.cy = c["x"], c["y"]
        else:
            ax = sc["axis"]
            self.kind = "axis"
            self.x1, self.y1, self.x2, self.y2 = (ax["x1"], ax["y1"],
                                                  ax["x2"], ax["y2"])
            dx, dy = self.x2 - self.x1, self.y2 - self.y1
            n = math.hypot(dx, dy)
            # The positive offset side: the axis direction turned clockwise.
            self.nx, self.ny = (-dy / n, dx / n) if n else (0.0, 0.0)

    def t(self, v):
        if self.points is not None:
            return self._piecewise(v)
        t = (v - self.frm) / (self.to - self.frm)
        return min(1.0, max(0.0, t)) if self.clamp else t

    def _piecewise(self, v):
        """The fraction of the scale for ``v``, linear between breakpoints and
        along the end segment past either end. ``clamp`` pins the value to the
        range first, as the linear map pins it at the end stop."""
        if self.clamp:
            v = min(self.hi, max(self.lo, v))
        pts = self.points
        i = 1
        while i < len(pts) - 1 and v > pts[i][0]:
            i += 1
        (v0, f0), (v1, f1) = pts[i - 1], pts[i]
        return f0 + (v - v0) * (f1 - f0) / (v1 - v0)

    def angle(self, v):
        return self.start + self.t(v) * self.sweep

    def at(self, v, offset=0.0):
        """The axis point for ``v``, moved ``offset`` along the normal."""
        t = self.t(v)
        return (self.x1 + t * (self.x2 - self.x1) + offset * self.nx,
                self.y1 + t * (self.y2 - self.y1) + offset * self.ny)

    def marks(self, every):
        """Multiples of ``every`` within the range, ends included, ascending,
        at most MAX_MARKS."""
        k0 = math.ceil(self.lo / every - 1e-9)
        k1 = math.floor(self.hi / every + 1e-9)
        return [k * every for k in range(k0, min(k1, k0 + MAX_MARKS - 1) + 1)]

    def regions(self, aux):
        """The limit regions, ascending: ``[(v1, v2, token), ...]``. A limit
        the key does not carry draws no region; a key with no limit at all
        draws none."""
        la, lw = aux["lowAlarm"], aux["lowWarn"]
        hw, ha = aux["highWarn"], aux["highAlarm"]
        if la is None and lw is None and hw is None and ha is None:
            return []
        out = []
        if la is not None:
            out.append((self.lo, la, "state.warning"))
        if lw is not None:
            out.append((self.lo if la is None else la, lw, "state.caution"))
        low_in = lw if lw is not None else (la if la is not None else self.lo)
        high_in = hw if hw is not None else (ha if ha is not None else self.hi)
        out.append((low_in, high_in, "state.valid"))
        if hw is not None:
            out.append((hw, self.hi if ha is None else ha, "state.caution"))
        if ha is not None:
            out.append((ha, self.hi, "state.warning"))
        clipped = []
        for v1, v2, token in out:
            v1, v2 = max(v1, self.lo), min(v2, self.hi)
            if v1 < v2:
                clipped.append((v1, v2, token))
        return clipped


def band_token(st):
    """The family's value colour for one input (spec section 6), as a token:
    the comparisons ``AbstractGauge.setColors`` makes against the same aux
    values. None on fail or old: nothing value-bound is drawn."""
    if _lost(st):
        return None
    if st["annunciate"]:
        return "state.warning"
    if st["bad"]:
        return "state.caution"
    v, aux = st["value"], st["aux"]
    if v is not None:
        if (aux["lowAlarm"] is not None and v < aux["lowAlarm"]) or (
                aux["highAlarm"] is not None and v > aux["highAlarm"]):
            return "state.warning"
        if (aux["lowWarn"] is not None and v < aux["lowWarn"]) or (
                aux["highWarn"] is not None and v > aux["highWarn"]):
            return "state.caution"
    return "ink.primary"


# --------------------------------------------------------------------------
# The walk
# --------------------------------------------------------------------------

def _walk(doc):
    """``(path, kind, body, layer, frame_maker)`` for every element in paint
    order; groups yield their children (with ``kind`` of the child) and are
    not themselves drawn. ``frame_maker`` is the list of group bodies above."""
    def visit(seq, prefix, layer, groups):
        for i, el in enumerate(seq or []):
            (kind, body), = el.items()
            path = f"{prefix}[{i}]"
            if kind == "group":
                yield from visit(body.get("draw"), f"{path}.draw", layer,
                                 groups + [body])
            else:
                yield path, kind, body, layer, groups
    yield from visit(doc.get("draw"), "draw", "draw", [])
    yield from visit(doc.get("on_fail"), "on_fail", "on_fail", [])


def runs(doc):
    """``(start, stop, count)``: the positions of ``draw`` and ``on_fail``'s
    elements in paint order (groups walked through, as ``_walk`` yields them)
    that are drawn every frame, from the first value-bound element to the last,
    and how many there are. The rest are drawn once per cache key (INS20,
    docs/instrument_art_spec.md section 8); B5 costs the two parts apart."""
    kinds = [kind for _where, kind, _b, _l, _g in _walk(doc)]
    start, stop = frame_run(kinds)
    return start, stop, len(kinds)


def _switches(decl, opts):
    """Each boolean option's value: the instance's when it is a boolean, else
    the file's default."""
    out = {}
    for name, o in decl.items():
        if o.get("kind") == "boolean":
            v = opts.get(name)
            out[name] = v if isinstance(v, bool) else o.get("default") is True
    return out


def _visible(body, groups, switches):
    return all(switches.get(b["visible_if"], False)
               for b in groups + [body] if "visible_if" in b)


class _Ops:
    def __init__(self):
        self.ops = []

    def add(self, kind, body, where):
        body = {k: v for k, v in body.items() if v is not None}
        if kind != "text" and "fill" not in body and "stroke" not in body:
            return  # draws nothing
        if kind == "text" and "fill" not in body:
            return
        if "stroke" not in body:
            for key in ("width", "dash", "cap", "join"):
                body.pop(key, None)
        if "fill" not in body:
            body.pop("fill_rule", None)
        body["from"] = where
        if len(self.ops) >= MAX_OPS:
            raise EvaluationLimit(f"more than {MAX_OPS} display-list ops")
        self.ops.append({kind: body})

    def extend(self, ops):
        """Ops already evaluated, counted toward the bound like any other."""
        if len(self.ops) + len(ops) > MAX_OPS:
            raise EvaluationLimit(f"more than {MAX_OPS} display-list ops")
        self.ops.extend(ops)


def _stroke_fields(fr, body, stroke):
    out = {"stroke": stroke}
    if stroke is not None:
        out["width"] = fr.len(body.get("width", 1))
        if body.get("dash"):
            out["dash"] = [fr.len(d) for d in body["dash"]]
    return out


def _text_op(ops, fr, body, text, fill, font, where):
    """A text op at the element's ``x, y`` (the baseline), plus its frame when
    the element asks for a box."""
    size = body["size"]
    anchor = body.get("anchor", "start")
    x, y = body["x"], body["y"]
    if body.get("box") and fill is not None:
        w = CHAR_ADVANCE * size * len(text)
        left = x - {"start": 0, "middle": w / 2, "end": w}[anchor] \
            - BOX_PAD * size
        top = y - BOX_ASCENT * size
        corners = [(left, top), (left + w + 2 * BOX_PAD * size, top),
                   (left + w + 2 * BOX_PAD * size, top + BOX_HEIGHT * size),
                   (left, top + BOX_HEIGHT * size)]
        if fr.rotation % 360 == 0:
            p0 = fr.pt(*corners[0])
            ops.add("rect", {"x": p0[0], "y": p0[1],
                             "w": fr.len(w + 2 * BOX_PAD * size),
                             "h": fr.len(BOX_HEIGHT * size),
                             "stroke": fill, "width": fr.len(1)}, where)
        else:
            ops.add("polygon", {"points": [fr.pt(*c) for c in corners],
                                "stroke": fill, "width": fr.len(1)}, where)
    p = fr.pt(x, y)
    ops.add("text", {"x": p[0], "y": p[1], "text": text, "font": font,
                     "size": fr.len(size), "fill": fill, "anchor": anchor,
                     "weight": body.get("weight")}, where)


def _base_frame(doc, span):
    """The canvas fitted and centred in ``span`` (spec section 7, Span)."""
    width, height = float(span[0]), float(span[1])
    cw, ch = doc["canvas"]["width"], doc["canvas"]["height"]
    s = min(width / cw, height / ch)
    ox, oy = (width - cw * s) / 2, (height - ch * s) / 2
    return _Frame((s, 0.0, ox, 0.0, s, oy), s, 0)


def _instance_options(doc, options):
    decl = {o["name"]: o for o in doc.get("options") or []}
    opts = {n: o.get("default") for n, o in decl.items()}
    opts.update({k: v for k, v in (options or {}).items() if k in decl})
    return decl, opts


def evaluate(doc, options, state, span, *, font_family=DEFAULT_FONT,
             theme=None, art=None, elements=None):
    """The display list for one description.

    ``doc`` must already be valid (``instrument_description.validate``).
    ``options`` overlays the file's defaults; ``state`` maps each input name to
    ``{value, old, bad, fail, annunciate, aux}``; ``span`` is ``(width,
    height)`` in pixels; ``font_family`` is the instrument's (used where an
    element names no font); ``theme`` maps colour tokens to the active theme's
    values. ``art``, when given, is ``evaluate_art`` for the same description,
    options, span and font family, taken as the list's first ops instead of
    evaluating the art again; the list is the same either way. ``elements``,
    when given, holds the positions (as ``runs`` counts them) of the only
    ``draw`` and ``on_fail`` elements to evaluate, and the art is left out:
    each element's ops read the inputs, never another element's ops, so the
    parts concatenated in paint order are the whole list."""
    width, height = float(span[0]), float(span[1])
    base = _base_frame(doc, span)
    decl, opts = _instance_options(doc, options)
    colours = _Colours(doc, opts, theme)
    switches = _switches(decl, opts)

    inputs = list(doc["inputs"])
    states = {n: input_state(state, n) for n in inputs}
    scale_in = doc["scale"]["input"]
    scale = _Scale(doc, states[scale_in]["aux"])
    any_lost = any(_lost(st) for st in states.values())
    label_alert = any(st["annunciate"] and not _lost(st)
                      for st in states.values())

    ops = _Ops()
    if elements is None and art is None:
        _art(ops, doc, base, colours, switches, font_family)
    elif elements is None:
        ops.extend(art)
    for index, (where, kind, body, layer, groups) in enumerate(_walk(doc)):
        if elements is not None and index not in elements:
            continue
        if layer == "on_fail" and not any_lost:
            continue
        if not _visible(body, groups, switches):
            continue
        fr = base
        for g in groups:
            fr = fr.group(g)

        def col(field, layer=layer, body=body):
            return colours.resolve(body.get(field), layer)

        if kind in STATIC_KINDS:
            _static(ops, fr, kind, body, col, colours, where, font_family,
                    label_alert and body.get("role") == "label")
            continue
        if kind in ("bands", "ticks", "tick_labels") and not scale.ok:
            continue
        if kind == "bands":
            lost = _lost(states[scale_in])
            for v1, v2, token in scale.regions(states[scale_in]["aux"]):
                c = colours.state(token) + (DIM_ALPHA if lost else "")
                _band(ops, fr, scale, body, v1, v2, c, where)
            continue
        if kind == "ticks":
            stroke = col("stroke")
            for v in scale.marks(body["every"]):
                _tick(ops, fr, scale, body, v, stroke, where)
            continue
        if kind == "tick_labels":
            fill = col("fill") or colours.state("ink.primary")
            font = body.get("font", font_family)
            for v in scale.marks(body["every"]):
                _tick_label(ops, fr, scale, body, v, fill, font, where)
            continue
        st = states[body.get("input", scale_in)]
        band = band_token(st)

        def vcol(field, body=body, band=band, col=col):
            if body.get(field) == BAND:
                return colours.state(band) if band else None
            return col(field)

        if kind == "readout":
            font = body.get("font", font_family)
            if _lost(st):
                _text_op(ops, fr, body, FAIL_TEXT,
                         colours.state("state.warning"), font, where)
                continue
            if st["value"] is None:
                continue
            if st["annunciate"]:
                fill = colours.state("state.warning")
            elif st["bad"]:
                fill = colours.state("state.caution")
            else:
                fill = vcol("fill") or colours.state("ink.primary")
            digits, decimals = mask_format(body["mask"], body.get("decimals"))
            _text_op(ops, fr, body, format_number(st["value"], decimals,
                                                  digits), fill, font, where)
            continue
        if _lost(st) or st["value"] is None or not scale.ok:
            continue
        if kind == "pointer":
            fill, stroke = vcol("fill"), vcol("stroke")
            if st["bad"]:
                caution = colours.state("state.caution")
                fill = caution if fill is not None else None
                stroke = caution if stroke is not None else None
            _pointer(ops, fr, scale, body, st["value"], fill, stroke, where)
        elif kind == "fill_bar":
            _fill_bar(ops, fr, scale, body, st["value"], vcol("fill"), where)

    return {"format": DISPLAY_LIST_FORMAT, "width": rnd(width),
            "height": rnd(height), "ops": ops.ops}


# --------------------------------------------------------------------------
# Art (docs/instrument_art_spec.md sections 3 and 4)
# --------------------------------------------------------------------------

def evaluate_art(doc, options, span, *, font_family=DEFAULT_FONT):
    """The art ops alone, as ``evaluate`` emits them first.

    They read only the description, the span, the ``art.visible_if`` option
    and the font family: no state and no theme (section 3.1). So the painter
    can draw them once per span and keep the image (section 8, INS14)."""
    if not doc.get("art"):
        return []
    decl, opts = _instance_options(doc, options)
    ops = _Ops()
    _art(ops, doc, _base_frame(doc, span), _Colours(doc, opts, None),
         _switches(decl, opts), font_family)
    return ops.ops


def _art(ops, doc, base, colours, switches, font_family):
    """The art ops, before every other op, each ``from: art[i]``. Art binds
    to nothing: no state, no option but the layer's ``visible_if``, no
    theme."""
    art = doc.get("art")
    if not art:
        return
    if "visible_if" in art and not switches.get(art["visible_if"], False):
        return
    gradients = art.get("gradients") or {}
    for i, el in enumerate(art["draw"]):
        (kind, body), = el.items()

        def col(field, body=body):
            return _art_paint(body.get(field), gradients, base)

        if kind == "text" and col("fill") is None:
            continue
        _static(ops, base, kind, body, col, colours, f"art[{i}]",
                font_family, False)


def _art_colour(value):
    """A literal art colour, lower-case; None for anything else, or for red
    or amber (B6 at run time: the validator has already refused them)."""
    if not (isinstance(value, str) and _ART_HEX.fullmatch(value)):
        return None
    return None if is_red_or_amber(value[:7]) else value.lower()


def _art_paint(value, gradients, base):
    if isinstance(value, str) and value.startswith(GRADIENT_PREFIX):
        grad = gradients.get(value[len(GRADIENT_PREFIX):])
        return _gradient(grad, base) if grad else None
    return _art_colour(value)


def _gradient(grad, base):
    """A gradient paint in span pixels. Without a matrix its points and
    radius map like any other; with one, they stay in gradient space and the
    matrix becomes the span transform times the file's matrix (SVG's order,
    linear entries to 0.00001, translation to 0.01)."""
    stops = [[off, _art_colour(c)] for off, c in grad["stops"]]
    if any(c is None for _off, c in stops):
        return None
    out = {}
    m = grad.get("matrix")
    if m is None:
        if "linear" in grad:
            x1, y1, x2, y2 = grad["linear"]
            out["linear"] = base.pt(x1, y1) + base.pt(x2, y2)
        else:
            cx, cy, r = grad["radial"]
            out["radial"] = base.pt(cx, cy) + [base.len(r)]
    else:
        key = "linear" if "linear" in grad else "radial"
        out[key] = [rnd(v) for v in grad[key]]
        A, B, C, D, E, F = base.m
        a, b, c, d, e, f = m
        out["matrix"] = [rnd5(A * a + B * b), rnd5(D * a + E * b),
                         rnd5(A * c + B * d), rnd5(D * c + E * d),
                         rnd(A * e + B * f + C), rnd(D * e + E * f + F)]
    out["stops"] = stops
    return out


def _curve_d(fr, d):
    """``d`` with every point mapped to span pixels, in the same grammar."""
    toks = d.split(" ")
    out, i = [], 0
    while i < len(toks):
        cmd = toks[i]
        out.append(cmd)
        i += 1
        for _ in range(CURVE_COMMAND_POINTS.get(cmd, 0)):
            x, y = fr.pt(float(toks[i]), float(toks[i + 1]))
            out += [d_number(x), d_number(y)]
            i += 2
    return " ".join(out)


def _static(ops, fr, kind, body, col, colours, where, font_family, alert):
    fill, stroke = col("fill"), col("stroke")
    rotated = fr.rotation % 360 != 0
    if kind == "circle":
        c = fr.pt(body["cx"], body["cy"])
        ops.add("circle", {"cx": c[0], "cy": c[1], "r": fr.len(body["r"]),
                           "fill": fill, **_stroke_fields(fr, body, stroke)},
                where)
    elif kind == "rect" and not rotated:
        p = fr.pt(body["x"], body["y"])
        ops.add("rect", {"x": p[0], "y": p[1], "w": fr.len(body["w"]),
                         "h": fr.len(body["h"]),
                         "rx": fr.len(body["rx"]) if body.get("rx") else None,
                         "fill": fill, **_stroke_fields(fr, body, stroke)},
                where)
    elif kind == "rect":
        # A rotated rect is a polygon; a rotated corner radius is dropped.
        x, y, w, h = body["x"], body["y"], body["w"], body["h"]
        pts = [fr.pt(x, y), fr.pt(x + w, y), fr.pt(x + w, y + h),
               fr.pt(x, y + h)]
        ops.add("polygon", {"points": pts, "fill": fill,
                            **_stroke_fields(fr, body, stroke)}, where)
    elif kind == "line":
        a, b = fr.pt(body["x1"], body["y1"]), fr.pt(body["x2"], body["y2"])
        ops.add("line", {"x1": a[0], "y1": a[1], "x2": b[0], "y2": b[1],
                         **_stroke_fields(fr, body, stroke)}, where)
    elif kind == "polyline":
        ops.add("polyline", {"points": [fr.pt(x, y) for x, y in
                                        body["points"]],
                             **_stroke_fields(fr, body, stroke)}, where)
    elif kind == "polygon":
        ops.add("polygon", {"points": [fr.pt(x, y) for x, y in
                                       body["points"]], "fill": fill,
                            **_stroke_fields(fr, body, stroke)}, where)
    elif kind == "arc":
        c = fr.pt(body["cx"], body["cy"])
        ops.add("arc", {"cx": c[0], "cy": c[1], "r": fr.len(body["r"]),
                        "start": rnd(body["start"] + fr.rotation),
                        "sweep": rnd(body["sweep"]),
                        **_stroke_fields(fr, body, stroke)}, where)
    elif kind == "curve":
        ops.add("curve", {"d": _curve_d(fr, body["d"]), "fill": fill,
                          **_stroke_fields(fr, body, stroke),
                          "cap": body.get("cap", "butt"),
                          "join": body.get("join", "miter"),
                          "fill_rule": body.get("fill_rule", "nonzero")},
                where)
    elif kind == "text":
        if fill is None:
            # A text op always has a fill: a text with none is ink.primary.
            fill = colours.state("ink.primary")
        if alert:
            fill = colours.state("state.warning")
        _text_op(ops, fr, body, body["text"], fill,
                 body.get("font", font_family), where)


def _band(ops, fr, scale, body, v1, v2, colour, where):
    w = body["width"]
    if scale.kind == "angle":
        a1, a2 = scale.angle(v1), scale.angle(v2)
        c = fr.pt(scale.cx, scale.cy)
        ops.add("arc", {"cx": c[0], "cy": c[1], "r": fr.len(body["r"]),
                        "start": rnd(a1 + fr.rotation), "sweep": rnd(a2 - a1),
                        "stroke": colour, "width": fr.len(w)}, where)
        return
    off = body["offset"]
    pts = [scale.at(v1, off - w / 2), scale.at(v2, off - w / 2),
           scale.at(v2, off + w / 2), scale.at(v1, off + w / 2)]
    ops.add("polygon", {"points": [fr.pt(x, y) for x, y in pts],
                        "fill": colour}, where)


def _tick(ops, fr, scale, body, v, stroke, where):
    length = body["length"]
    if scale.kind == "angle":
        a = scale.angle(v)
        x1, y1 = _polar(scale.cx, scale.cy, body["r"], a)
        x2, y2 = _polar(scale.cx, scale.cy, body["r"] - length, a)
    else:
        off = body["offset"]
        # Toward the axis: a tick at offset 0 runs to the negative side.
        sign = 1 if off >= 0 else -1
        x1, y1 = scale.at(v, off)
        x2, y2 = scale.at(v, off - sign * length)
    a, b = fr.pt(x1, y1), fr.pt(x2, y2)
    ops.add("line", {"x1": a[0], "y1": a[1], "x2": b[0], "y2": b[1],
                     **_stroke_fields(fr, body, stroke)}, where)


def _tick_label(ops, fr, scale, body, v, fill, font, where):
    if scale.kind == "angle":
        x, y = _polar(scale.cx, scale.cy, body["r"], scale.angle(v))
    else:
        x, y = scale.at(v, body["offset"])
    size = body["size"]
    text = format_number(v, body.get("decimals", 0))
    p = fr.pt(x, y + LABEL_DROP * size)
    ops.add("text", {"x": p[0], "y": p[1], "text": text, "font": font,
                     "size": fr.len(size), "fill": fill, "anchor": "middle"},
            where)


def _pointer(ops, fr, scale, body, v, fill, stroke, where):
    if scale.kind == "angle":
        a = scale.angle(v)
        px, py = body["pivot"]["x"], body["pivot"]["y"]
        pts = []
        for x, y in body["shape"]:
            rx, ry = _rotate(x, y, a)
            pts.append(fr.pt(px + rx, py + ry))
    else:
        ax, ay = scale.at(v)
        pts = [fr.pt(ax + x, ay + y) for x, y in body["shape"]]
    ops.add("polygon", {"points": pts, "fill": fill,
                        **_stroke_fields(fr, body, stroke)}, where)


def _fill_bar(ops, fr, scale, body, v, fill, where):
    w = body["width"]
    v0 = scale.frm
    pts = [scale.at(v0, -w / 2), scale.at(v, -w / 2), scale.at(v, w / 2),
           scale.at(v0, w / 2)]
    ops.add("polygon", {"points": [fr.pt(x, y) for x, y in pts],
                        "fill": fill}, where)
