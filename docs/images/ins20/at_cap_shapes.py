#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""At-cap candidates for the split drawing cost (INS20 evidence; see
README.md): INS19's costliest shapes per unit, repeated and topped up with a
circle so each sits just under a cap. ``frame_*`` files put the shapes in the
value-bound run (between two pointers, drawn every frame) at FRAME_CAP;
``static_*`` files put them below the run (drawn once per cache key) at
STATIC_CAP. Writes one YAML file per shape to OUT.

    REPO=. python3 docs/images/ins20/at_cap_shapes.py OUT [FRAME_CAP [STATIC_CAP]]
"""
import json
import os
import sys
from pathlib import Path

REPO = Path(os.environ["REPO"])
sys.path.insert(0, str(REPO / "src"))
from pyefis.editor import instrument_description as idesc  # noqa: E402

BODY = (REPO / "conformance/instrument_description/valid/minimal.yaml").read_text().split("\n", 3)[3]
OUT = Path(sys.argv[1])
OUT.mkdir(exist_ok=True)
FRAME_CAP = float(sys.argv[2]) if len(sys.argv) > 2 else idesc.MAX_FRAME_COST
STATIC_CAP = float(sys.argv[3]) if len(sys.argv) > 3 else idesc.MAX_STATIC_COST
PL = [[(i % 2) * 100, (i * 7) % 100] for i in range(64)]
POINTER = {"pointer": {"pivot": {"x": 50, "y": 50}, "shape": [[-2, 5], [0, -40], [2, 5]], "fill": "ink.primary"}}


def dump(el):
    return json.dumps(el, separators=(", ", ": "))


def doc_text(under=(), run=()):
    """minimal.yaml with ``under`` before its pointer and ``run`` after it,
    closed by a second pointer."""
    head, sep, tail = BODY.partition("\ndraw:\n")
    first, nl, rest = tail.partition("\n")
    return (head + sep + "".join(f"  - {dump(e)}\n" for e in under) + first + nl
            + "".join(f"  - {dump(e)}\n" for e in (list(run) + [POINTER] if run else [])) + rest)


def cost(text):
    doc, _ = idesc.parse(text.encode())
    c = idesc.drawing_cost(doc)
    return c, [str(r) for r in idesc.validate(doc, shipped_types=frozenset())]


def fit(name, key, unit, cap, max_n=256):
    """Largest count n of unit elements with cost <= cap - 1, then a filler
    circle radius by bisection to land at cap - 0.3."""
    def make(els):
        return doc_text(run=els) if key == "frame" else doc_text(under=els)
    n = 0
    while n < max_n and cost(make([unit] * (n + 1)))[0][key] <= cap - 1:
        n += 1
    big = {"circle": {"cx": 50, "cy": 50, "r": 50, "stroke": "ink.primary", "width": 1}}
    extra = []
    while cost(make([unit] * n + extra + [big]))[0][key] <= cap - 0.3:
        extra.append(big)
    lo, hi = 0.01, 50.0
    for _ in range(60):
        mid = (lo + hi) / 2
        fill = {"circle": {"cx": 50, "cy": 50, "r": round(mid, 2), "stroke": "ink.primary", "width": 1}}
        if cost(make([unit] * n + extra + [fill]))[0][key] <= cap - 0.3:
            lo = mid
        else:
            hi = mid
    fill = {"circle": {"cx": 50, "cy": 50, "r": round(lo, 2), "stroke": "ink.primary", "width": 1}}
    t = make([unit] * n + extra + [fill])
    c, ref = cost(t)
    (OUT / f"{name}.yaml").write_text(t)
    print(f"{name:34} n={n:4} frame={c['frame']:.2f} static={c['static']:.2f} refusals={ref}")


text = {"text": {"x": 0, "y": 50, "text": "W8@#" * 8, "size": 10}}
for key, cap in (("frame", FRAME_CAP), ("static", STATIC_CAP)):
    fit(f"{key}_text_s10", key, text, cap)
    fit(f"{key}_text_s20", key, {"text": {**text["text"], "size": 20}}, cap)
    for sc in ((5, 10, 20) if key == "frame" else (20, 50)):
        q = [[(x - 50) * sc / 100, (y - 50) * sc / 100] for x, y in PL]
        fit(f"{key}_star_rot37_s{sc}", key, {"group": {"rotate": 37, "translate": [50, 50], "draw": [{"polygon": {"points": q, "fill": "ink.primary"}}]}}, cap)
        fit(f"{key}_poly_rot60_w1_s{sc}", key, {"group": {"rotate": 60, "translate": [50, 50], "draw": [{"polyline": {"points": q, "stroke": "ink.primary", "width": 1}}]}}, cap)
        fit(f"{key}_poly_rot45_w10_s{sc}", key, {"group": {"rotate": 45, "translate": [50, 50], "draw": [{"polyline": {"points": q, "stroke": "ink.primary", "width": sc / 10}}]}}, cap)
# Value-bound shapes in the run itself: boxed readouts, and dense pointers.
readout = {"readout": {"x": 50, "y": 60, "mask": "0" * 8, "size": 10, "fill": "band", "anchor": "middle"}}
fit("frame_readout_s10", "frame", readout, FRAME_CAP)
star = [[(x - 50) * 0.1, (y - 50) * 0.1] for x, y in PL]
fit("frame_pointer_star", "frame", {"pointer": {"pivot": {"x": 50, "y": 50}, "shape": star, "fill": "ink.primary"}}, FRAME_CAP)
