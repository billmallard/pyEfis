#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Write or check the art-limit files of the instrument-description corpus.

The art limits (docs/instrument_art_spec.md section 7) are too large to write
by hand: a file at every cap (``valid/art_limits.yaml``) and, for each cap, a
file one past it that is otherwise valid (``invalid/b5_*.yaml``). Each is
``valid/minimal.yaml`` with an ``art`` block added.

The drawing-cost limits (INS19, INS20) are written here too: a file just
under the three cost caps (``valid/drawing_cost_limits.yaml``), one just past
each, and the four INS14 stress cases, which every count limit accepts.

    PYTHONPATH=src python tools/described_art_corpus.py --check   # exit 1 on a drift
    PYTHONPATH=src python tools/described_art_corpus.py --write   # regenerate
"""

import argparse
import json
import sys
from pathlib import Path

from pyefis.editor import instrument_description as idesc

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "conformance" / "instrument_description"

ART_FILE_BYTES = 256 * 1024
FILE_BYTES = 64 * 1024
ART_ELEMENTS = 1024
CURVE_POINTS = 4096
FILE_CURVE_POINTS = 16384
D_LENGTH = 90112
GRADIENTS = 32
STOPS = 16

WIDE = "-12345.67"   # the widest number the grammar allows, 9 characters


def minimal_body():
    """valid/minimal.yaml without its two header lines."""
    text = (CORPUS / "valid" / "minimal.yaml").read_text(encoding="utf-8")
    body = text.split("\n", 3)[3]
    assert body.startswith("format:"), "minimal.yaml's header moved"
    return body


def short_d(points):
    """``points`` coordinate pairs in short numbers, M then L, a hundredth of
    a unit apart, so the count is the only limit the curve meets."""
    parts = ["M 1 2"] + [f"L {'1.01' if i % 2 else '1'} 2"
                         for i in range(1, points)]
    return " ".join(parts)


def wide_d(points):
    """``points`` pairs of the widest numbers: 21 + 22 per point after the
    first."""
    return " ".join([f"M {WIDE} {WIDE}"] + [f"L {WIDE} {WIDE}"] * (points - 1))


def longest_d():
    """Exactly D_LENGTH characters and CURVE_POINTS points: the widest d with
    a closing Z, one number a character short to land on the bound."""
    d = wide_d(CURVE_POINTS) + " Z"
    d = d.replace(f"M {WIDE}", "M -12345.6", 1)
    assert len(d) == D_LENGTH, len(d)
    return d


def stops(n):
    return "[" + ", ".join(
        f'[{i / (n - 1):.4g}, "#{(16 * i) % 256:02x}{(16 * i) % 256:02x}'
        f'{(16 * i) % 256:02x}"]' for i in range(n)) + "]"


def art_block(curves=(), gradients=0, stops_each=2, fillers=0):
    lines = ["", "art:"]
    if gradients:
        lines.append("  gradients:")
        for g in range(gradients):
            lines.append(f"    g{g}: {{linear: [0, 0, 100, 0], "
                         f"stops: {stops(stops_each)}}}")
    lines.append("  draw:")
    for d in curves:
        lines.append(f'    - curve: {{d: "{d}", fill: "#c0c0c0"}}')
    fill = "gradient.g0" if gradients else '"#808080"'
    for i in range(fillers):
        lines.append(f"    - circle: {{cx: {i % 100}, cy: {i // 100}, r: 1, "
                     f"fill: {fill}}}")
    return "\n".join(lines) + "\n"


def padded(text, size):
    """``text`` with a trailing comment that brings it to ``size`` bytes."""
    room = size - len(text.encode("utf-8")) - 2
    assert room >= 0, (size, len(text))
    return text + "#" + " " * room + "\n"


def header(lines):
    return "".join(f"# {line}\n" for line in lines) + "\n"


def build():
    body = minimal_body()
    files = {}

    four = [longest_d()] + [short_d(CURVE_POINTS)] * 3
    text = header([
        "Every art limit at once (docs/instrument_art_spec.md section 7):",
        f"{ART_ELEMENTS} art elements, {GRADIENTS} gradients of {STOPS} "
        f"stops, four curves of {CURVE_POINTS} points",
        f"({FILE_CURVE_POINTS} in the file), one d of exactly {D_LENGTH} "
        f"characters, and {ART_FILE_BYTES} bytes.",
        "Written by tools/described_art_corpus.py.",
    ]) + body + art_block(four, GRADIENTS, STOPS, ART_ELEMENTS - 4)
    files["valid/art_limits.yaml"] = padded(text, ART_FILE_BYTES)

    def invalid(name, lines, art, size=None):
        text = header(lines + ["valid/minimal.yaml with one change. Written "
                               "by tools/described_art_corpus.py."]) \
            + body + art
        files[f"invalid/{name}.yaml"] = padded(text, size) if size else text

    invalid("b5_art_elements", [
        f"Refused under B5: {ART_ELEMENTS + 1} art elements, at most "
        f"{ART_ELEMENTS}."], art_block(fillers=ART_ELEMENTS + 1))
    invalid("b5_curve_points", [
        f"Refused under B5: one curve of {CURVE_POINTS + 1} points, at most "
        f"{CURVE_POINTS}."], art_block([short_d(CURVE_POINTS + 1)]))
    per = -(-(FILE_CURVE_POINTS + 1) // 5)
    rest = FILE_CURVE_POINTS + 1 - 4 * per
    invalid("b5_art_total_points", [
        f"Refused under B5: {FILE_CURVE_POINTS + 1} curve points in the "
        f"file, at most {FILE_CURVE_POINTS};",
        f"no curve past {CURVE_POINTS}."],
        art_block([short_d(per)] * 4 + [short_d(rest)]))
    invalid("b5_curve_d_length", [
        f"Refused under B5: a d of {D_LENGTH + 1} characters, at most "
        f"{D_LENGTH}, holding {CURVE_POINTS} points."],
        art_block([wide_d(CURVE_POINTS) + " Z"]))
    invalid("b5_art_gradients", [
        f"Refused under B5: {GRADIENTS + 1} gradients, at most "
        f"{GRADIENTS}."], art_block(gradients=GRADIENTS + 1, fillers=1))
    invalid("b5_gradient_stops", [
        f"Refused under B5: a gradient of {STOPS + 1} stops, at most "
        f"{STOPS}."], art_block(gradients=1, stops_each=STOPS + 1, fillers=1))
    invalid("b5_art_file_size", [
        f"Refused under B5: {ART_FILE_BYTES + 1} bytes with art, at most "
        f"{ART_FILE_BYTES}."], art_block(fillers=1), ART_FILE_BYTES + 1)
    invalid("b5_file_size_no_art", [
        f"Refused under B5: {FILE_BYTES + 1} bytes without art, at most "
        f"{FILE_BYTES} (the version 1 limit stands)."], "",
        FILE_BYTES + 1)
    files.update(build_cost(body, header))
    return files


# The drawing-cost files. Text of 32 characters at size 10 on a 100-unit
# canvas is the costliest shape per unit measured on the Pi 5 at 800 px, in
# both layers (spec section 7): Qt draws glyphs that large as outlines.
COST_TEXT = "W8@#" * 8
COST_MARGIN = 0.3


def _dump(el):
    return json.dumps(el, separators=(", ", ": "))


# minimal.yaml's pointer, drawn again to close a value-bound run: what lies
# between the two is drawn every frame (INS20).
POINTER = {"pointer": {"pivot": {"x": 50, "y": 50},
                       "shape": [[-2, 5], [0, -40], [2, 5]],
                       "fill": "ink.primary"}}


def _with(body, draw=(), art=(), gradients=None, run=()):
    """``body`` with ``draw`` before its pointer (static, below the run),
    ``run`` after it and closed by a second pointer (drawn every frame), and
    an ``art`` block."""
    text = body
    if run:
        head, sep, tail = text.partition("\ndraw:\n")
        first, nl, rest = tail.partition("\n")
        text = head + sep + first + nl + "".join(
            f"  - {_dump(e)}\n" for e in list(run) + [POINTER]) + rest
    if draw:
        text = text.replace("\ndraw:\n", "\ndraw:\n" + "".join(
            f"  - {_dump(e)}\n" for e in draw), 1)
    if art:
        text += "\nart:\n"
        if gradients:
            text += "  gradients:\n" + "".join(
                f"    {k}: {_dump(v)}\n" for k, v in gradients.items())
        text += "  draw:\n" + "".join(f"    - {_dump(e)}\n" for e in art)
    return text


def _cost(text):
    doc, refusals = idesc.parse(text.encode("utf-8"))
    assert doc is not None, refusals
    return idesc.drawing_cost(doc)


def _to_cost(key, target, unit, ring, make):
    """``make(elements)`` with as many ``unit`` as stay under ``target`` in
    the cost's ``key`` part, then a circle outline (``ring`` with its radius
    set) sized to land within 0.01 below it."""
    n = 0
    while _cost(make([unit] * (n + 1)))[key] < target - 1:
        n += 1
    lo, hi = 0.0, 50.0
    for _ in range(40):
        mid = round((lo + hi) / 2, 2)
        r = {"circle": dict(ring["circle"], r=mid)}
        if _cost(make([unit] * n + [r]))[key] <= target:
            lo = mid
        else:
            hi = mid
        if hi - lo <= 0.01:
            break
    text = make([unit] * n + [{"circle": dict(ring["circle"], r=lo)}])
    got = _cost(text)[key]
    assert target - 0.05 <= got <= target, (key, target, got)
    return text


def across(n, side=100):
    """``n`` points, every segment crossing the canvas (INS14 stress)."""
    return " ".join(["M 0 0"] + [f"L {(i % 2) * side} {(i * 7) % side}"
                                 for i in range(1, n)])


def build_cost(body, header):
    files = {}
    text = {"text": {"x": 0, "y": 50, "text": COST_TEXT, "size": 10}}
    art_text = {"text": dict(text["text"], fill="#c0c0c0")}
    ring = {"circle": {"cx": 50, "cy": 50, "r": 1, "stroke": "ink.primary",
                       "width": 1}}
    art_ring = {"circle": dict(ring["circle"], stroke="#c0c0c0")}
    frame_cap, static_cap, art_cap = (idesc.MAX_FRAME_COST,
                                      idesc.MAX_STATIC_COST,
                                      idesc.MAX_ART_COST)

    def els(text_, layer):
        doc = idesc.parse(text_.encode())[0]
        return doc["draw"] if layer == "draw" else doc["art"]["draw"]

    def all_three(frame_target, static_target, art_target):
        run = _to_cost("frame", frame_target, text, ring,
                       lambda e: _with(body, run=e))
        run_els = els(run, "draw")[1:-1]
        # With one art text already, so the file is read under the art
        # size limit while the static part grows.
        draw = _to_cost("static", static_target, text, ring,
                        lambda e: _with(body, draw=e, run=run_els,
                                        art=[art_text]))
        draw_els = els(draw, "draw")[:-(len(run_els) + 2)]
        return _to_cost("art", art_target, art_text, art_ring,
                        lambda e: _with(body, draw=draw_els, run=run_els,
                                        art=e))

    files["valid/drawing_cost_limits.yaml"] = header([
        "Just under the three drawing-cost limits (docs/instrument_art_spec.md "
        "section 7.1):",
        f"the value-bound run costs within 0.05 of {frame_cap} canvas sides a "
        f"frame, the rest of draw within",
        f"0.05 of {static_cap} once per cache key, art within 0.05 of "
        f"{art_cap}.",
        "Size-10 text, the costliest shape per unit measured. Written by "
        "tools/described_art_corpus.py.",
    ]) + all_three(frame_cap - COST_MARGIN, static_cap - COST_MARGIN,
                   art_cap - COST_MARGIN)

    def invalid(name, lines, text_):
        files[f"invalid/{name}.yaml"] = header(
            lines + ["valid/minimal.yaml with one change. Written by "
                     "tools/described_art_corpus.py."]) + text_

    invalid("b5_frame_cost", [
        f"Refused under B5: the value-bound run costs "
        f"{frame_cap + COST_MARGIN:g} canvas sides a frame, at most "
        f"{frame_cap}."],
        _to_cost("frame", frame_cap + COST_MARGIN, text, ring,
                 lambda e: _with(body, run=e)))
    invalid("b5_static_cost", [
        f"Refused under B5: draw outside the value-bound run costs "
        f"{static_cap + COST_MARGIN:g} canvas sides once per cache key, at "
        f"most {static_cap}."],
        _to_cost("static", static_cap + COST_MARGIN, text, ring,
                 lambda e: _with(body, draw=e)))
    invalid("b5_art_cost", [
        f"Refused under B5: art costs {art_cap + COST_MARGIN:g} canvas "
        f"sides, at most {art_cap}."],
        _to_cost("art", art_cap + COST_MARGIN, art_text, art_ring,
                 lambda e: _with(body, art=e)))
    # The INS14 stress cases (docs/images/ins14/stress.py), each valid under
    # every count limit and each seconds to draw on the Pi 5.
    stops = [[round(i / 15, 4), "#%02x%02x%02x80" % ((16 * i,) * 3)]
             for i in range(16)]
    polyline = {"polyline": {"points": [[(i % 2) * 100, (i * 7) % 100]
                                        for i in range(64)],
                             "stroke": "#c0c0c0", "width": 100}}
    invalid("b5_cost_wide_curve", [
        "Refused under B5: one 4096-point art curve of width 100 crossing "
        "the canvas,",
        "4.4 s to draw once at 480 px on the Pi 5 (INS14)."],
        _with(body, art=[{"curve": {"d": across(4096), "stroke": "#c0c0c0",
                                    "width": 100}}]))
    invalid("b5_cost_gradient_circles", [
        "Refused under B5: 1024 canvas-sized circles with a translucent "
        "radial gradient (INS14)."],
        _with(body, art=[{"circle": {"cx": 50, "cy": 50, "r": 50,
                                     "fill": "gradient.g"}}] * 1024,
              gradients={"g": {"radial": [50, 50, 50], "stops": stops}}))
    invalid("b5_cost_wide_polylines", [
        "Refused under B5, version 1 only: 16 polylines of 64 points at "
        "width 100,",
        "2.5 s to draw at 480 px on the Pi 5 (INS14)."],
        _with(body, draw=[polyline] * 16))
    invalid("b5_cost_curve_in_draw", [
        "Refused under B5: one 1024-point curve of width 1 crossing the "
        "canvas, in draw (INS14)."],
        _with(body, draw=[{"curve": {"d": across(1024),
                                     "stroke": "#c0c0c0"}}]))
    return files


# Every description that parses carries its drawing cost in manifest.json, so
# both validators are held to the same number on every file, not only to the
# verdict (INS19).
COST_TOLERANCE = 1e-9


def manifest_with_costs(text, files):
    """manifest.json's text with each description's ``cost`` set from the
    corpus on disk, with ``files`` (name -> text) taking precedence."""
    manifest = json.loads(text)
    for entry in manifest["descriptions"]:
        name = entry["file"]
        raw = files[name].encode("utf-8") if name in files else \
            (CORPUS / name).read_bytes()
        doc, _ = idesc.parse(raw)
        cost = idesc.drawing_cost(doc) if isinstance(doc, dict) else None
        if cost is None:
            entry.pop("cost", None)
        else:
            entry["cost"] = cost
    return json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"


def _costs_drift(on_disk, wanted):
    a = {e["file"]: e.get("cost") for e in json.loads(on_disk)["descriptions"]}
    b = {e["file"]: e.get("cost") for e in json.loads(wanted)["descriptions"]}
    if a.keys() != b.keys():
        return True
    for name, want in b.items():
        have = a[name]
        if (have is None) != (want is None):
            return True
        if want is not None and any(
                abs(have.get(k, float("inf")) - v) > COST_TOLERANCE
                for k, v in want.items()):
            return True
    return False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    drift = []
    files = build()
    for name, text in files.items():
        path = CORPUS / name
        if args.write:
            path.write_text(text, encoding="utf-8")
        elif not path.exists() or path.read_text(encoding="utf-8") != text:
            drift.append(name)
    manifest = CORPUS / "manifest.json"
    on_disk = manifest.read_text(encoding="utf-8")
    wanted = manifest_with_costs(on_disk, files)
    if args.write:
        manifest.write_text(wanted, encoding="utf-8")
    elif _costs_drift(on_disk, wanted):
        drift.append("manifest.json (costs)")
    for name in drift:
        print(f"drift: {name}")
    return 1 if drift else 0


if __name__ == "__main__":
    sys.exit(main())
