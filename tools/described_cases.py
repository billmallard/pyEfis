#!/usr/bin/env python3
#  SPDX-License-Identifier: GPL-2.0-or-later
"""Write or check the evaluation cases of the instrument-description corpus.

Each case under ``conformance/instrument_description/cases/`` is one JSON file:
a description (a path under the corpus), the instance options, the bus state
of each input, the span, the font and the theme, with the display list both
evaluators must produce (``docs/instrument_description_spec.md`` section 9).

    PYTHONPATH=src python tools/described_cases.py --check   # exit 1 on a drift
    PYTHONPATH=src python tools/described_cases.py --write   # regenerate

``--write`` takes the pyEfis evaluator's output as the expectation. Only run it
for a change the spec already describes, and read the diff of every case it
rewrites: a case that moves without a spec change is a regression, not a new
expectation. tests/instruments/described/test_evaluate.py pins the geometry
in closed form, independently of these files.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "conformance" / "instrument_description"
CASES_DIR = CORPUS / "cases"
CASE_FORMAT = "makerplane.conformance_case/1"

LIMITS = {"Min": 0, "Max": 100, "lowAlarm": 10, "lowWarn": 25,
          "highWarn": 80, "highAlarm": 90}


def st(value, aux=LIMITS, **flags):
    out = {"value": value, "old": False, "bad": False, "fail": False,
           "annunciate": False, "aux": dict(aux)}
    out.update(flags)
    return out


OIL = "valid/oil_pressure_dial.yaml"
BAR = "valid/horizontal_bar.yaml"
PRIM = "valid/primitives.yaml"
MINIMAL = "valid/minimal.yaml"
ART = "valid/art_face.yaml"
CURVE = "valid/curve_in_draw.yaml"
FUEL = {"Min": 0, "Max": 30, "lowAlarm": 3, "lowWarn": 6}
ASI = "valid/printed_scale_asi.yaml"
PBAR = "valid/printed_scale_bar.yaml"
IAS = {"Min": 0, "Max": 300, "lowAlarm": None, "lowWarn": 50,
       "highWarn": 160, "highAlarm": 200}

# name -> (description, why, span, options, state, theme)
CASES = {
    "oil_live": (OIL, "the worked example, live, inside the green", (300, 300),
                 {}, {"value": st(62)}, {}),
    "oil_fail": (OIL, "fail: no pointer, red XXX, bands dimmed, OFF flag",
                 (300, 300), {}, {"value": st(62, fail=True)}, {}),
    "oil_old": (OIL, "old draws as fail", (300, 300), {},
                {"value": st(62, old=True)}, {}),
    "oil_bad": (OIL, "bad: last value, pointer and readout amber",
                (300, 300), {}, {"value": st(62, bad=True)}, {}),
    "oil_annunciate": (OIL, "annunciate: readout and label red",
                       (300, 300), {}, {"value": st(62, annunciate=True)}, {}),
    "oil_high_alarm": (OIL, "past highAlarm: the band colour is red",
                       (300, 300), {}, {"value": st(95)}, {}),
    "oil_low_warn": (OIL, "below lowWarn: the band colour is amber",
                     (300, 300), {}, {"value": st(20)}, {}),
    "oil_clamped": (OIL, "past Max with clamp: the pointer pins at the end "
                    "stop, the readout shows the value", (300, 300), {},
                    {"value": st(130)}, {}),
    "oil_no_limits": (OIL, "a key with no limits draws no bands",
                      (300, 300), {},
                      {"value": st(62, {"Min": 0, "Max": 100})}, {}),
    "oil_high_only": (OIL, "only high limits: green from the range start",
                      (300, 300), {},
                      {"value": st(62, {"Min": 0, "Max": 100, "highWarn": 80,
                                        "highAlarm": 90})}, {}),
    "oil_no_range": (OIL, "aux.Min missing: nothing scale-bound is drawn, "
                     "the readout still is", (300, 300), {},
                     {"value": st(62, {"Max": 100})}, {}),
    "oil_missing_input": (OIL, "an input absent from the state is failed",
                          (300, 300), {}, {}, {}),
    "oil_never_written": (OIL, "value null: value-bound elements not drawn",
                          (300, 300), {}, {"value": st(None)}, {}),
    "oil_options": (OIL, "instance options: readout and bands off, a "
                    "marking colour, and a red face refused (B6, default "
                    "used)", (300, 300),
                    {"show_readout": False, "show_bands": False,
                     "marking_color": "#00ffff", "face_color": "#ff0000"},
                    {"value": st(62)}, {}),
    "oil_theme": (OIL, "a theme colour is used; a theme that makes a token "
                  "red falls back to the built-in value", (300, 300), {},
                  {"value": st(62)},
                  {"ink.secondary": "#c0c0c0", "line.border": "#ff0000"}),
    "oil_wide_span": (OIL, "a wide span: the canvas is centred, aspect kept",
                      (400, 200), {}, {"value": st(62)}, {}),
    "bar_live": (BAR, "an axis scale: fill bar, offset bands, ticks, pointer",
                 (480, 120), {}, {"qty": st(22, FUEL)}, {}),
    "bar_low_alarm": (BAR, "below lowAlarm: fill bar and readout red",
                      (480, 120), {}, {"qty": st(2, FUEL)}, {}),
    "bar_fail": (BAR, "fail on an axis scale", (480, 120), {},
                 {"qty": st(22, FUEL, fail=True)}, {}),
    "bar_ticks_off": (BAR, "a boolean option hides the ticks", (240, 60),
                      {"show_ticks": False}, {"qty": st(22, FUEL)}, {}),
    "prim_live": (PRIM, "every static primitive, groups, a reversed range, a "
                  "second input", (320, 200), {},
                  {"value": st(3), "second": st(4.567)}, {}),
    "prim_second_fail": (PRIM, "one input failed: on_fail drawn, the other "
                         "input still drawn, label not red", (320, 200), {},
                         {"value": st(3, annunciate=True),
                          "second": st(4.5, fail=True)}, {}),
    "prim_second_bad": (PRIM, "bad on an input whose readout has no band "
                        "fill: the readout still turns amber", (320, 200), {},
                        {"value": st(5), "second": st(4.5, bad=True)}, {}),
    "prim_group_hidden": (PRIM, "visible_if on a group hides its children",
                          (320, 200), {"show_group": False},
                          {"value": st(7), "second": st(-0.004)}, {}),
    "minimal_mid": (MINIMAL, "closed form: value 50 points at 12 o'clock",
                    (200, 200), {}, {"value": st(50)}, {}),
    "asi_printed_numerals": (ASI, "scale.points: the pointer at 80 kt sits "
                             "on the printed 80 kt graduation, not where a "
                             "linear scale puts it", (300, 300), {},
                             {"value": st(80, IAS)}, {}),
    "bar_printed_scale": (PBAR, "scale.points on an axis: the fill bar and "
                          "pointer at 10 gal reach half the bar", (480, 120),
                          {}, {"qty": st(10, FUEL)}, {}),
    "art_live": (ART, "art first, each from art[i]: gradients mapped to the "
                 "span, curves, bold text; the live parts on top", (300, 300),
                 {}, {"value": st(62)}, {}),
    "art_fail": (ART, "fail: the art is drawn unchanged; no pointer, red "
                 "XXX, on_fail on top", (300, 300), {},
                 {"value": st(62, fail=True)}, {}),
    "art_hidden": (ART, "art.visible_if false: no art op, the live parts "
                   "unchanged", (300, 300), {"show_art": False},
                   {"value": st(62)}, {}),
    "art_wide_span": (ART, "a wide span: the gradient matrix takes the "
                      "centring offset, a matrix-free gradient's points move",
                      (400, 200), {}, {"value": st(62)},
                      {"ink.primary": "#e0e0e0"}),
    "curve_live": (CURVE, "curve in draw: a token, an option colour, a dash, "
                   "a rotated group; bold text", (200, 200), {},
                   {"value": st(50)}, {}),
    "curve_fail": (CURVE, "fail: the on_fail curve in red, square caps",
                   (200, 200), {"show_arc": False},
                   {"value": st(50, fail=True)}, {}),
}


def build(name):
    from pyefis.instruments.described.evaluate import evaluate
    from pyefis.editor.instrument_description import parse
    desc, why, span, options, state, theme = CASES[name]
    doc, refusals = parse((CORPUS / desc).read_bytes())
    assert not refusals, (desc, refusals)
    case = {"format": CASE_FORMAT, "description": desc, "why": why,
            "span": list(span), "font_family": "DejaVu Sans Condensed",
            "theme": theme, "options": options, "state": state}
    case["expect"] = evaluate(doc, options, state, span,
                              font_family=case["font_family"], theme=theme)
    return case


def dump(case):
    return json.dumps(case, indent=1, sort_keys=False) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    drift = []
    CASES_DIR.mkdir(exist_ok=True)
    for name in CASES:
        path = CASES_DIR / f"{name}.json"
        text = dump(build(name))
        if args.write:
            path.write_text(text, encoding="utf-8")
        elif not path.exists() or path.read_text(encoding="utf-8") != text:
            drift.append(path.name)
    stray = sorted(p.name for p in CASES_DIR.glob("*.json")
                   if p.stem not in CASES)
    for name in drift:
        print(f"drift: {name}")
    for name in stray:
        print(f"not generated here: {name}")
    return 1 if drift or stray else 0


if __name__ == "__main__":
    sys.exit(main())
