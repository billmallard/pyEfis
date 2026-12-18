#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Write or check the art-limit files of the instrument-description corpus.

The art limits (docs/instrument_art_spec.md section 7) are too large to write
by hand: a file at every cap (``valid/art_limits.yaml``) and, for each cap, a
file one past it that is otherwise valid (``invalid/b5_*.yaml``). Each is
``valid/minimal.yaml`` with an ``art`` block added.

    PYTHONPATH=src python tools/described_art_corpus.py --check   # exit 1 on a drift
    PYTHONPATH=src python tools/described_art_corpus.py --write   # regenerate
"""

import argparse
import sys
from pathlib import Path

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
    """``points`` coordinate pairs in short numbers: M then L."""
    parts = ["M 1 2"] + [f"L {i % 97} {i % 89}" for i in range(1, points)]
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
        lines.append(f'    - curve: {{d: "{d}", stroke: "#c0c0c0"}}')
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
    return files


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    drift = []
    for name, text in build().items():
        path = CORPUS / name
        if args.write:
            path.write_text(text, encoding="utf-8")
        elif not path.exists() or path.read_text(encoding="utf-8") != text:
            drift.append(name)
    for name in drift:
        print(f"drift: {name}")
    return 1 if drift else 0


if __name__ == "__main__":
    sys.exit(main())
