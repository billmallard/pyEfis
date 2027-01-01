#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Paint time of every corpus file, the measured faces and a set of hostile
shapes, layer by layer (INS19 evidence; see README.md). Each file is drawn
by the evaluator and painter at the worst-case key range: art once
(uncached), then draw and on_fail.

    REPO=. PROTO=<ins12_prototype dir> QT_QPA_PLATFORM=offscreen \
        python3 docs/images/ins19/cost_vs_time.py 800 > sandbox_800.jsonl

PROTO is optional: it adds the INS12 prototype's converted faces (out/), which
stay outside the repository. DUMP=<file> writes every description as JSON.
"""
import copy
import glob
import json
import math
import os
import statistics
import sys
import time
from pathlib import Path

REPO = Path(os.environ["REPO"])
PROTO = Path(os.environ.get("PROTO", ""))
sys.path[:0] = [str(REPO / "src"), str(REPO)]

import yaml  # noqa: E402

MIN = yaml.safe_load((REPO / "conformance/instrument_description/valid/minimal.yaml").read_text())


def base_doc(canvas=(100, 100)):
    d = copy.deepcopy(MIN)
    d["canvas"] = {"width": canvas[0], "height": canvas[1]}
    return d


def face_doc(path):
    a = json.loads(Path(path).read_text())
    d = base_doc((a["canvas"]["width"], a["canvas"]["height"]))
    grads, els = {}, []
    for el in a["art"]:
        (k, b), = el.items()
        b = dict(b)
        for f in ("fill", "stroke"):
            if isinstance(b.get(f), dict):
                n = f"g{len(grads)}"
                grads[n] = b[f]
                b[f] = "gradient." + n
        if k == "text" and "fill" not in b:
            b["fill"] = "#000000"
        els.append({("curve" if k == "path" else k): b})
    d["art"] = {"draw": els}
    if grads:
        d["art"]["gradients"] = grads
    return d


def across(n, side=100):
    return " ".join(["M 0 0"] + [f"L {(i % 2) * side} {(i * 7) % side}" for i in range(1, n)])


def ring(n, cx=50, cy=50, r=45):
    pts = [f"{cx + r * math.cos(2 * math.pi * i / n):.2f} {cy + r * math.sin(2 * math.pi * i / n):.2f}" for i in range(n)]
    return "M " + pts[0] + " " + " ".join("L " + p for p in pts[1:]) + " Z"


def rot_d(d, th, c=50, ox=None, oy=None):
    toks = d.split(" ")
    out = []
    i = 0
    a = math.radians(th)
    while i < len(toks):
        out.append(toks[i])
        n = {"M": 1, "L": 1, "C": 3, "Q": 2}.get(toks[i], 0)
        i += 1
        for _ in range(n):
            x, y = float(toks[i]) - c, float(toks[i + 1]) - c
            X = x * math.cos(a) - y * math.sin(a) + (c if ox is None else ox + c)
            Y = x * math.sin(a) + y * math.cos(a) + (c if oy is None else oy + c)
            out += [f"{X:.2f}", f"{Y:.2f}"]
            i += 2
    return " ".join(out)


def synth():
    out = {}

    def art(name, els, grads=None):
        d = base_doc()
        d["art"] = {"draw": els}
        if grads:
            d["art"]["gradients"] = grads
        out["art:" + name] = d

    def draw(name, els):
        d = base_doc()
        d["draw"] = d["draw"] + els
        out["draw:" + name] = d

    for w in (1, 10, 100):
        for n in (256, 1024, 4096):
            art(f"zigzag n{n} w{w}", [{"curve": {"d": across(n), "stroke": "#c0c0c0", "width": w}}])
    for n in (1024, 4096):
        art(f"ring n{n} w2", [{"curve": {"d": ring(n), "stroke": "#c0c0c0", "width": 2}}])
        art(f"ring n{n} fill", [{"curve": {"d": ring(n), "fill": "#c0c0c0"}}])
    art("zigzag n4096 fill", [{"curve": {"d": across(4096), "fill": "#c0c0c0"}}])
    # many horizontal full-width lines on the same rows
    art("hlines 1024 w1", [{"line": {"x1": 0, "y1": 50 + (i % 4), "x2": 100, "y2": 50 + (i % 4), "stroke": "#c0c0c0", "width": 1}} for i in range(1024)])
    art("vlines 1024 w1", [{"line": {"x1": (i % 97) + 1, "y1": 0, "x2": (i % 97) + 1, "y2": 100, "stroke": "#c0c0c0", "width": 1}} for i in range(1024)])
    art("diag lines 1024 w1", [{"line": {"x1": 0, "y1": 0, "x2": 100, "y2": 100, "stroke": "#c0c0c0", "width": 1}} for i in range(1024)])
    stops = [[i / 15, "#%02x%02x%02x80" % (16 * i, 16 * i, 16 * i)] for i in range(16)]
    art("1024 gradient circles", [{"circle": {"cx": 50, "cy": 50, "r": 50, "fill": "gradient.g"}} for _ in range(1024)], {"g": {"radial": [50, 50, 50], "stops": stops}})
    art("1024 flat circles", [{"circle": {"cx": 50, "cy": 50, "r": 50, "fill": "#c0c0c0"}} for _ in range(1024)])
    art("1024 translucent rects", [{"rect": {"x": 0, "y": 0, "w": 100, "h": 100, "fill": "#c0c0c080"}} for _ in range(1024)])
    art("1024 stroked circles w100", [{"circle": {"cx": 50, "cy": 50, "r": 50, "stroke": "#c0c0c0", "width": 100}} for _ in range(1024)])
    art("1024 small circles", [{"circle": {"cx": (i * 13) % 100, "cy": (i * 7) % 100, "r": 2, "fill": "#c0c0c0"}} for i in range(1024)])
    art("dashed circles 64 tiny", [{"curve": {"d": ring(64), "stroke": "#c0c0c0", "width": 1, "dash": [0.02, 0.02]}} for _ in range(64)])
    art("dashed circles 64 w10 tiny", [{"curve": {"d": ring(64), "stroke": "#c0c0c0", "width": 10, "dash": [0.1, 0.1]}} for _ in range(64)])
    art("text 1024x32 s10", [{"text": {"x": 0, "y": 10 + (i % 90), "text": "W" * 32, "size": 10, "fill": "#c0c0c0"}} for i in range(1024)])
    art("text 256x32 s100", [{"text": {"x": 0, "y": 100, "text": "W8@#" * 8, "size": 100, "fill": "#c0c0c0"}} for i in range(256)])
    art("text 64x32 s500", [{"text": {"x": 0, "y": 100, "text": "W8@#" * 8, "size": 500, "fill": "#c0c0c0"}} for i in range(64)])
    for th in (45, 60, 90):
        art(f"rot{th} zigzag n1024 w10", [{"curve": {"d": rot_d(across(1024), th), "stroke": "#c0c0c0", "width": 10}}])
        art(f"rot{th} zigzag n256 w1", [{"curve": {"d": rot_d(across(256), th), "stroke": "#c0c0c0", "width": 1}}])
    art("1024 small dense curves", [{"curve": {"d": rot_d(across(64, 5), 60, 2.5, (i * 13) % 95, (i * 7) % 95), "stroke": "#c0c0c0", "width": 1}} for i in range(1024)])
    art("text 1024x32 s20", [{"text": {"x": 0, "y": 20 + (i % 80), "text": "W8@#" * 8, "size": 20, "fill": "#c0c0c0"}} for i in range(1024)])
    art("text 1024x32 s50", [{"text": {"x": 0, "y": 50 + (i % 50), "text": "W8@#" * 8, "size": 50, "fill": "#c0c0c0"}} for i in range(1024)])
    art("1024 gradient-stroked circles w50", [{"circle": {"cx": 50, "cy": 50, "r": 40, "stroke": "gradient.g", "width": 50}} for _ in range(1024)], {"g": {"radial": [50, 50, 50], "stops": stops}})
    art("1024 linear gradient rects", [{"rect": {"x": 0, "y": 0, "w": 100, "h": 100, "fill": "gradient.g"}} for _ in range(1024)], {"g": {"linear": [0, 0, 100, 100], "stops": stops}})
    art("dashed lines w100 tiny", [{"line": {"x1": 0, "y1": 50, "x2": 100, "y2": 50, "stroke": "#c0c0c0", "width": 100, "dash": [1, 1]}} for _ in range(64)])
    # version 1 draw
    pl = [[(i % 2) * 100, (i * 7) % 100] for i in range(64)]
    for w in (1, 10, 100):
        draw(f"16 polylines 64 w{w}", [{"polyline": {"points": pl, "stroke": "ink.primary", "width": w}}] * 16)
    draw("curve 1024 w1", [{"curve": {"d": across(1024), "stroke": "ink.primary"}}])
    draw("200 polygons 64 fill", [{"polygon": {"points": pl, "fill": "ink.primary"}}] * 200)
    draw("200 circles w100", [{"circle": {"cx": 50, "cy": 50, "r": 50, "stroke": "ink.primary", "width": 100}}] * 200)
    draw("200 arcs dash tiny w20", [{"arc": {"cx": 50, "cy": 50, "r": 50, "start": 0, "sweep": 360, "stroke": "ink.primary", "width": 20, "dash": [0.2, 0.2]}}] * 200)
    draw("200 text 32 s200", [{"text": {"x": 0, "y": 100, "text": "W8@#" * 8, "size": 200}}] * 200)
    draw("group rot45 16 polylines w10", [{"group": {"rotate": 45, "translate": [50, 50], "draw": [{"polyline": {"points": [[x - 50, y - 50] for x, y in pl], "stroke": "ink.primary", "width": 10}}] * 16}}])
    draw("tick_labels 8x128 s20", [{"tick_labels": {"r": 40, "every": 1, "size": 20}}] * 8)
    draw("256 dense small polylines rot", [{"group": {"rotate": 60, "translate": [(i * 13) % 90 + 5, (i * 7) % 90 + 5], "draw": [{"polyline": {"points": [[x / 20 - 2.5, y / 20 - 2.5] for x, y in pl], "stroke": "ink.primary", "width": 1}}]}} for i in range(255)])
    draw("group rot60 16 polylines w1", [{"group": {"rotate": 60, "translate": [50, 50], "draw": [{"polyline": {"points": [[x - 50, y - 50] for x, y in pl], "stroke": "ink.primary", "width": 1}}] * 16}}])
    draw("group rot90 16 polylines w10", [{"group": {"rotate": 90, "translate": [50, 50], "draw": [{"polyline": {"points": [[x - 50, y - 50] for x, y in pl], "stroke": "ink.primary", "width": 10}}] * 16}}])
    draw("200 star polygons rot", [{"group": {"rotate": 37, "translate": [50, 50], "draw": [{"polygon": {"points": [[x - 50, y - 50] for x, y in pl], "fill": "ink.primary"}}] * 200}}])
    draw("256 lines w100", [{"line": {"x1": 0, "y1": 50, "x2": 100, "y2": 50, "stroke": "ink.primary", "width": 100}}] * 255)
    draw("ticks 8x128 len100 w10", [{"ticks": {"r": 50, "every": 0.5, "length": 100, "stroke": "ink.primary", "width": 10}}] * 8)
    return out


def corpus():
    out = {}
    for f in sorted(glob.glob(str(REPO / "conformance/instrument_description/valid/*.yaml"))):
        out["corpus:" + Path(f).name] = yaml.safe_load(Path(f).read_text())
    out["face:alt_badseed"] = yaml.safe_load((REPO / "docs/images/ins14/alt_badseed.yaml").read_text())
    if PROTO:
        for f in sorted(glob.glob(str(PROTO / "out/*.art.json"))):
            out["face:" + Path(f).name.split(".")[0]] = face_doc(f)
    return out


def main():
    spans = [int(s) for s in sys.argv[1:]] or [480]
    only = os.environ.get("ONLY")
    import tests.mock_db.client
    import tests.mock_db.scheduler
    sys.modules["pyavtools.fix.client"] = tests.mock_db.client
    sys.modules["pyavtools.scheduler"] = tests.mock_db.scheduler
    from PyQt6.QtGui import QColor, QImage, QPainter
    from PyQt6.QtWidgets import QApplication
    from pyefis.instruments.described import evaluate as ev
    from pyefis.instruments.described import paint
    app = QApplication.instance() or QApplication(sys.argv[:1])  # noqa: F841
    docs = {**corpus(), **synth()}
    for name, doc in docs.items():
        if only and only not in name:
            continue
        inputs = list(doc["inputs"])
        state = {n: {"value": 50.0, "old": False, "bad": False, "fail": False, "annunciate": False,
                     "aux": {"Min": 0, "Max": 100000, "lowAlarm": 20000, "lowWarn": 40000, "highWarn": 60000, "highAlarm": 80000}} for n in inputs}
        for span in spans:
            try:
                dl = ev.evaluate(doc, {}, state, (span, span))
            except Exception as exc:  # noqa
                print(json.dumps({"name": name, "span": span, "error": repr(exc)}), flush=True)
                continue
            art = [o for o in dl["ops"] if next(iter(o.values()))["from"].startswith("art")]
            frame = [o for o in dl["ops"] if not next(iter(o.values()))["from"].startswith("art")]
            img = QImage(span, span, QImage.Format.Format_ARGB32_Premultiplied)
            res = {"name": name, "span": span, "art_ops": len(art), "frame_ops": len(frame)}
            for key, ops in (("art_ms", art), ("frame_ms", frame)):
                if not ops:
                    res[key] = 0.0
                    continue
                ts = []
                for _ in range(3):
                    img.fill(QColor("#000000"))
                    p = QPainter(img)
                    t = time.perf_counter()
                    paint.paint_ops(p, ops)
                    p.end()
                    ts.append((time.perf_counter() - t) * 1000)
                    if ts[-1] > 2000:
                        break
                res[key] = round(statistics.median(ts), 2)
            print(json.dumps(res), flush=True)
    if os.environ.get("DUMP"):
        Path(os.environ["DUMP"]).write_text(json.dumps(docs))


if __name__ == "__main__":
    main()
