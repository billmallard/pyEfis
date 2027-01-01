#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""At-cap candidates (INS19 evidence; see README.md): the shapes costliest per
unit in the sandbox, repeated and topped up with a circle so each sits just
under its drawing-cost cap. Writes one YAML file per shape to OUT.

    REPO=. python3 docs/images/ins19/at_cap_shapes.py OUT
"""
import json
import math
import os
import sys
from pathlib import Path

REPO = Path(os.environ["REPO"])
sys.path.insert(0, str(REPO / "src"))
from pyefis.editor import instrument_description as idesc  # noqa: E402

BODY = (REPO / "conformance/instrument_description/valid/minimal.yaml").read_text().split("\n", 3)[3]
OUT = Path(sys.argv[1])
OUT.mkdir(exist_ok=True)
PL = [[(i % 2) * 100, (i * 7) % 100] for i in range(64)]


def across(n, side=100):
    return " ".join(["M 0 0"] + [f"L {(i % 2) * side} {(i * 7) % side}" for i in range(1, n)])


def rot_d(d, th, c=50):
    toks, out, i, a = d.split(" "), [], 0, math.radians(th)
    while i < len(toks):
        out.append(toks[i])
        n = {"M": 1, "L": 1, "C": 3, "Q": 2}.get(toks[i], 0)
        i += 1
        for _ in range(n):
            x, y = float(toks[i]) - c, float(toks[i + 1]) - c
            out += [f"{x * math.cos(a) - y * math.sin(a) + c:.2f}", f"{x * math.sin(a) + y * math.cos(a) + c:.2f}"]
            i += 2
    return " ".join(out)


def dump(el):
    return json.dumps(el, separators=(", ", ": "))


def doc_text(draw=(), art=(), grads=None):
    text = BODY
    if draw:
        text = text.replace("\ndraw:\n", "\ndraw:\n" + "".join(f"  - {dump(e)}\n" for e in draw), 1)
    if art:
        text += "\nart:\n"
        if grads:
            text += "  gradients:\n" + "".join(f"    {k}: {dump(v)}\n" for k, v in grads.items())
        text += "  draw:\n" + "".join(f"    - {dump(e)}\n" for e in art)
    return text


def cost(text):
    doc, ref = idesc.parse(text.encode())
    c = idesc.drawing_cost(doc)
    return c, [str(r) for r in idesc.validate(doc, shipped_types=frozenset()) if r.rule != "B5" or "cost" in r.message]


def fit(name, layer, unit, cap, maker, max_n):
    """Largest count n of unit elements with cost <= cap - margin, then a
    filler circle radius by bisection to land at cap - 0.3."""
    key = "frame" if layer == "draw" else "art"
    n = 0
    while n < max_n:
        t = maker([unit] * (n + 1), None)
        if cost(t)[0][key] > cap - 1:
            break
        n += 1
    col = "#c0c0c0" if layer == "art" else "ink.primary"
    big = {"circle": {"cx": 50, "cy": 50, "r": 50, "stroke": col, "width": 1}}
    extra = []
    while cost(maker([unit] * n + extra + [big], None))[0][key] <= cap - 0.3:
        extra.append(big)
    lo, hi = 0.01, 50.0
    for _ in range(60):
        mid = (lo + hi) / 2
        fill = {"circle": {"cx": 50, "cy": 50, "r": round(mid, 2), "stroke": col, "width": 1}}
        if cost(maker([unit] * n + extra + [fill], None))[0][key] <= cap - 0.3:
            lo = mid
        else:
            hi = mid
    fill = {"circle": {"cx": 50, "cy": 50, "r": round(lo, 2), "stroke": col, "width": 1}}
    t = maker([unit] * n + extra + [fill], None)
    c, ref = cost(t)
    (OUT / f"{name}.yaml").write_text(t)
    print(f"{name:34} n={n:4} cost frame={c['frame']:.2f} art={c['art']:.2f} refusals={ref}")


def draw_maker(units, fill):
    return doc_text(draw=units + ([fill] if fill else []))


def art_maker_g(grads):
    def m(units, fill):
        return doc_text(art=units + ([fill] if fill else []), grads=grads)
    return m


F, A = idesc.MAX_FRAME_COST, idesc.MAX_ART_COST
text = {"text": {"x": 0, "y": 50, "text": "W8@#" * 8, "size": 10}}
fit("frame_text_s10", "draw", text, F, draw_maker, 256)
fit("frame_text_s20", "draw", dict(text={**text["text"], "size": 20}), F, draw_maker, 256)
for sc in (20, 50):
    q = [[(x - 50) * sc / 100, (y - 50) * sc / 100] for x, y in PL]
    fit(f"frame_star_rot37_s{sc}", "draw", {"group": {"rotate": 37, "translate": [50, 50], "draw": [{"polygon": {"points": q, "fill": "ink.primary"}}]}}, F, draw_maker, 256)
    fit(f"frame_poly_rot60_w1_s{sc}", "draw", {"group": {"rotate": 60, "translate": [50, 50], "draw": [{"polyline": {"points": q, "stroke": "ink.primary", "width": 1}}]}}, F, draw_maker, 256)
    fit(f"frame_poly_rot45_w10_s{sc}", "draw", {"group": {"rotate": 45, "translate": [50, 50], "draw": [{"polyline": {"points": q, "stroke": "ink.primary", "width": sc / 10}}]}}, F, draw_maker, 256)
    fit(f"art_rot60_zigzag_w1_s{sc}", "art", {"curve": {"d": rot_d(across(64, sc), 60, sc / 2), "stroke": "#c0c0c0", "width": 1}}, A, art_maker_g(None), 1000)
atext = {"text": {"x": 0, "y": 50, "text": "W8@#" * 8, "size": 10, "fill": "#c0c0c0"}}
fit("art_text_s10", "art", atext, A, art_maker_g(None), 1000)
stops = [[i / 15, "#%02x%02x%02x80" % (16 * i, 16 * i, 16 * i)] for i in range(16)]
fit("art_gradient_circles", "art", {"circle": {"cx": 50, "cy": 50, "r": 50, "fill": "gradient.g"}}, A, art_maker_g({"g": {"radial": [50, 50, 50], "stops": stops}}), 1000)
fit("art_ring4096_fill", "art", {"curve": {"d": "M 95 50 " + " ".join(f"L {50 + 45 * math.cos(2 * math.pi * i / 4096):.2f} {50 + 45 * math.sin(2 * math.pi * i / 4096):.2f}" for i in range(1, 4096)) + " Z", "fill": "#c0c0c0"}}, A, art_maker_g(None), 4)
